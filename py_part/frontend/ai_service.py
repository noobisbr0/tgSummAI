# ai_service.py
import logging
import time
import aiohttp
import json
from datetime import datetime
from config import OPENROUTER_API_KEY, OPENROUTER_DEFAULT_MODEL

# Импортируем наш DataCleaner
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from data_cleaner import DataCleaner


class AIService:
    def __init__(self):
        self.data_cleaner = DataCleaner(chunk_size=400, overlap=20)
        self.logger = logging.getLogger(__name__)
    
    async def initialize(self):
        """Инициализация сервиса"""
        await self.data_cleaner.initialize()
        self.logger.info("DataCleaner инициализирован")
    
    @staticmethod
    async def _make_openrouter_request(messages, model=None, max_tokens=500, temperature=0.7, max_retries=3):
        """Выполнение запроса к OpenRouter API"""
        if model is None:
            model = OPENROUTER_DEFAULT_MODEL
            
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "HTTP-Referer": "https://your-app-domain.com",
            "X-Title": "AI Summary Bot"
        }
        
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        
        for attempt in range(max_retries):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers=headers,
                        json=payload
                    ) as response:
                        if response.status == 200:
                            result = await response.json()
                            return result["choices"][0]["message"]["content"]
                        else:
                            error_text = await response.text()
                            logging.error(f"Ошибка OpenRouter API: {response.status} - {error_text}")
                            
                            if response.status == 429 and attempt < max_retries - 1:
                                wait_time = 2 ** attempt
                                logging.warning(f"Превышен лимит запросов. Повторная попытка через {wait_time} сек.")
                                time.sleep(wait_time)
                                continue
                            
                            return f"Ошибка API: {response.status}"
            
            except Exception as e:
                logging.error(f"Ошибка при запросе к OpenRouter: {e}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    time.sleep(wait_time)
                else:
                    return "Произошла ошибка при обращении к API. Пожалуйста, попробуйте позже."
    
    async def process_messages_with_cleaning(self, messages):
        """
        Обработка сообщений с очисткой данных (как в ml.py)
        
        Args:
            messages: Список сообщений
            
        Returns:
            tuple: (очищенные_сообщения, общий_маппинг, группы_сущностей)
        """
        formatted_messages = []
        all_mapping = {}
        all_ner_groups = set()
        
        for msg in messages:
            if msg.get('text'):
                sender = msg.get('from', {}).get('first_name', 'Пользователь')
                original_text = msg['text']
                
                # Очищаем текст
                cleaned_result = await self.data_cleaner.clean_text(original_text)
                cleaned_text = cleaned_result["cleaned_text"]
                
                # Сохраняем маппинги для восстановления
                for hash_key, word in cleaned_result["mapping"].items():
                    all_mapping[hash_key] = word
                
                all_ner_groups.update(cleaned_result["ner_groups"])
                
                # Markdown форматирование
                formatted_messages.append(f"**{sender}**: {cleaned_text}")
                
                self.logger.debug(f"Сообщение обработано: {len(cleaned_result['mapping'])} сущностей")
        
        self.logger.info(f"Всего обработано сообщений: {len(formatted_messages)}")
        self.logger.info(f"Всего сущностей для восстановления: {len(all_mapping)}")
        self.logger.info(f"Группы сущностей: {list(all_ner_groups)}")
        
        return formatted_messages, all_mapping, list(all_ner_groups)
    
    async def summarize_text(self, messages):
        """Суммаризация текстовых сообщений с очисткой данных (как в ml.py)"""
        try:
            # Обрабатываем сообщения с очисткой
            formatted_messages, all_mapping, all_ner_groups = await self.process_messages_with_cleaning(messages)
            
            if not formatted_messages:
                return "Нет текстовых сообщений для суммаризации."
            
            system_prompt = """Ты - помощник, который создает краткие и информативные резюме обсуждений в Telegram на русском языке. 
            Используй Markdown форматирование в ответах:
            - **жирный текст** для выделения ключевых моментов
            - *курсив* для дополнительных комментариев
            - Используй маркированные списки с символами • или -
            - Разделяй секции с помощью заголовков
            - Используй переносы строк для разделения параграфов
            
            Формат ответа должен быть красивым и читаемым в Markdown."""
            
            user_prompt = """
            Ниже приведены сообщения из чата Telegram. Пожалуйста, создай краткое резюме обсуждения на русском языке, 
            выделив основные темы, решения и важные моменты. Используй **Markdown форматирование** для лучшей читаемости.
            
            **Сообщения:**
            """ + "\n".join(formatted_messages)
            
            api_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
            # Получаем суммаризацию (на очищенных данных)
            summary = await self._make_openrouter_request(api_messages)
            
            # Восстанавливаем оригинальные сущности в суммаризации (как в ml.py)
            if all_mapping:
                restored_summary = self.data_cleaner.restore_text(summary, all_mapping, all_ner_groups)
                
                # Проверяем восстановление
                verification = self.data_cleaner.verify_restoration(
                    summary,  # Оригинальная суммаризация (с заменами)
                    restored_summary,  # Восстановленная суммаризация
                    all_mapping
                )
                
                self.logger.info(f"Восстановление суммаризации: {verification['success_rate']:.1%} успешно")
                
                if not verification["perfect_restoration"]:
                    self.logger.warning(f"Не все сущности восстановлены: {verification['failed_entities'][:5] if verification['failed_entities'] else 'нет'}")
                
                return restored_summary
            
            return summary
        
        except Exception as e:
            self.logger.error(f"Ошибка при суммаризации текста: {e}")
            return "Произошла ошибка при создании резюме. Пожалуйста, попробуйте позже."
    
    async def analyze_topics(self, messages):
        """Анализ основных тем обсуждения с очисткой данных (как в ml.py)"""
        try:
            # Обрабатываем сообщения с очисткой
            formatted_messages, all_mapping, all_ner_groups = await self.process_messages_with_cleaning(messages)
            
            if not formatted_messages:
                return "Нет текстовых сообщений для анализа тем."
            
            system_prompt = """Ты - аналитик, который выявляет основные темы и тренды в обсуждениях на русском языке.
            Используй **Markdown форматирование** для структурирования ответа:
            - **Жирный текст** для заголовков разделов
            - *Курсив* для комментариев и наблюдений
            - Маркированные списки для перечисления
            - Используй эмодзи для визуального выделения
            - Разделяй параграфы пустыми строками
            """
            
            user_prompt = """
            Ниже приведены сообщения из чата Telegram. Пожалуйста, проанализируй эти сообщения и выдели:
            
            **Основные темы обсуждения (3-5 тем)**
            **Ключевые вопросы или проблемы**
            **Общее настроение обсуждения**
            **Наиболее активные участники и их роли**
            
            Используй **Markdown форматирование** для лучшей читаемости. 
            
            **Сообщения:**
            """ + "\n".join(formatted_messages)
            
            api_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
            # Получаем анализ тем (на очищенных данных)
            topics_analysis = await self._make_openrouter_request(api_messages, max_tokens=600)
            
            # Восстанавливаем оригинальные сущности (как в ml.py)
            if all_mapping:
                restored_analysis = self.data_cleaner.restore_text(topics_analysis, all_mapping, all_ner_groups)
                
                # Проверяем восстановление
                verification = self.data_cleaner.verify_restoration(
                    topics_analysis,
                    restored_analysis,
                    all_mapping
                )
                
                self.logger.info(f"Восстановление анализа: {verification['success_rate']:.1%} успешно")
                
                return restored_analysis
            
            return topics_analysis
        
        except Exception as e:
            self.logger.error(f"Ошибка при анализе тем: {e}")
            return "Произошла ошибка при анализе тем обсуждения. Пожалуйста, попробуйте позже."
    
    async def export_chat_data(self, messages, format_type="text"):
        """Экспорт данных чата в различных форматах (как в ml.py)"""
        try:
            if not messages:
                return "Нет сообщений для экспорта."
            
            if format_type == "text":
                # Экспорт в текстовом формате с восстановлением
                formatted_messages, all_mapping, all_ner_groups = await self.process_messages_with_cleaning(messages)
                
                # Восстанавливаем при экспорте
                restored_messages = []
                for msg, cleaned_msg in zip(messages, formatted_messages):
                    sender = msg.get('from', {}).get('first_name', 'Пользователь')
                    date = msg.get('date', '')
                    
                    if date:
                        if isinstance(date, datetime):
                            date_str = date.strftime("%Y-%m-%d %H:%M:%S")
                        else:
                            date_str = str(date)
                    else:
                        date_str = "Дата неизвестна"
                    
                    # Восстанавливаем сообщение
                    restored_msg = self.data_cleaner.restore_text(cleaned_msg, all_mapping, all_ner_groups)
                    restored_messages.append(f"**[{date_str}] {sender}**: {restored_msg}")
                
                return "\n".join(restored_messages)
            
            elif format_type == "json":
                # Экспорт в JSON с метаданными очистки
                cleaned_messages = []
                for msg in messages:
                    cleaned_msg = msg.copy()
                    if 'text' in cleaned_msg:
                        cleaned_result = await self.data_cleaner.clean_text(cleaned_msg['text'])
                        cleaned_msg['text'] = cleaned_result["cleaned_text"]
                        cleaned_msg['cleaning_info'] = {
                            'mapping': cleaned_result['mapping'],
                            'ner_groups': cleaned_result.get('ner_groups', []),
                            'original_text': cleaned_result['original_text']
                        }
                    cleaned_messages.append(cleaned_msg)
                
                return json.dumps(cleaned_messages, ensure_ascii=False, indent=2, default=str)
            
            elif format_type == "summary":
                # Создаем краткое резюме с Markdown форматированием
                system_prompt = """Создай красивое резюме на русском языке с использованием **Markdown форматирования**.
                Используй:
                - **Жирный текст** для заголовков
                - Маркированные списки
                - *Курсив* для выделения
                - Эмодзи для визуального оформления
                - Разделяй параграфы пустыми строками
                """
                
                formatted_messages, all_mapping, all_ner_groups = await self.process_messages_with_cleaning(messages)
                
                user_prompt = f"Создай краткое маркированное резюме на русском языке для этих сообщений:\n\n" + "\n".join(formatted_messages)
                
                api_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
                
                summary = await self._make_openrouter_request(api_messages, max_tokens=400)
                
                # Восстанавливаем оригинальные сущности
                if all_mapping:
                    restored_summary = self.data_cleaner.restore_text(summary, all_mapping, all_ner_groups)
                    return restored_summary
                
                return summary
            
            else:
                return "Неподдерживаемый формат экспорта."
        
        except Exception as e:
            logging.error(f"Ошибка при экспорте данных чата: {e}")
            return "Произошла ошибка при экспорте данных. Пожалуйста, попробуйте позже."