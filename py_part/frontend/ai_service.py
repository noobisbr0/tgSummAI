from data_cleaner import DataCleaner
import logging
import time
import aiohttp
import json
import re
import asyncio
from datetime import datetime
from config import OPENROUTER_API_KEY, OPENROUTER_DEFAULT_MODEL

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))


class OpenRouterClient:
    """Клиент для выполнения запросов к OpenRouter API."""

    def __init__(self, api_key: str, default_model: str):
        self.api_key = api_key
        self.default_model = default_model
        self.logger = logging.getLogger(__name__)

    async def make_request(
            self, messages, model=None, max_tokens=500,
            temperature=0.7, max_retries=3):
        """Выполнение запроса к OpenRouter API"""
        if model is None:
            model = self.default_model

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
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
                # Сессия создается один раз на все попытки
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers=headers,
                        json=payload,
                        timeout=aiohttp.ClientTimeout(total=30)
                    ) as response:
                        if response.status == 200:
                            result = await response.json()
                            return result["choices"][0]["message"]["content"]
                        else:
                            error_text = await response.text()
                            logging.error(
                                f"Ошибка OpenRouter API: "
                                f"{response.status} - {error_text}"
                            )

                            if response.status == 429 and \
                                    attempt < max_retries - 1:
                                wait_time = 2 ** attempt
                                logging.warning(
                                    "Превышен лимит запросов. Повторная "
                                    f"попытка через {wait_time} сек."
                                )
                                await asyncio.sleep(wait_time)
                                continue

                            return f"Ошибка API: {response.status}"

            except Exception as e:
                logging.error(f"Ошибка при запросе к OpenRouter: {e}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                else:
                    return (
                        "Произошла ошибка при обращении"
                        " к API. Пожалуйста, попробуйте позже."
                    )


class HtmlCleaner:
    """Сервис для очистки и экранирования HTML."""

    @staticmethod
    def escape_html(text: str) -> str:
        """
        Экранирование HTML символов для Telegram HTML парсера

        Args:
            text: Текст для экранирования

        Returns:
            Экранированный текст
        """
        if not text:
            return text

        # Только заменяем символы, которые могут сломать HTML
        html_escape_table = {
            "&": "&amp;",
            '"': "&quot;",
            "'": "&#39;"
        }

        # Сначала обрабатываем разрешенные HTML теги
        allowed_tags = ['b', 'i', 'u', 's', 'code', 'pre']

        # Временные маркеры для разрешенных тегов
        temp_markers = {}
        for tag in allowed_tags:
            open_tag = f"<{tag}>"
            close_tag = f"</{tag}>"
            if open_tag in text:
                temp_markers[open_tag] = f"__TAG_{tag}_OPEN__"
                temp_markers[close_tag] = f"__TAG_{tag}_CLOSE__"

        # Заменяем разрешенные теги временными маркерами
        for original, marker in temp_markers.items():
            text = text.replace(original, marker)

        # экранируем оставшиеся HTML символы
        result = []
        for char in text:
            if char == '&':
                result.append('&amp;')
            elif char == '<':
                result.append('&lt;')
            elif char == '>':
                result.append('&gt;')
            elif char == '"':
                result.append('&quot;')
            elif char == "'":
                result.append('&#39;')
            else:
                result.append(char)

        text = ''.join(result)

        # Восстанавливаем разрешенные теги
        for marker, original in temp_markers.items():
            text = text.replace(original, marker)

        # Убираем двойное экранирование
        text = text.replace('&amp;amp;', '&amp;')
        text = text.replace('&amp;lt;', '&lt;')
        text = text.replace('&amp;gt;', '&gt;')

        return text

    @staticmethod
    def clean_html_response(text: str) -> str:
        """
        Очистка HTML ответа от ИИ

        Args:
            text: Текст с HTML от ИИ

        Returns:
            Очищенный HTML текст
        """
        if not text:
            return text

        # 1. Убираем экранированные теги
        text = text.replace(
            '&lt;',
            '<').replace(
            '&gt;',
            '>').replace(
            '&amp;',
            '&')

        # 2. Убираем вложенные теги
        # (например, <b><b>текст</b></b> -> <b>текст</b>)
        # Убираем все закрывающие теги,
        # затем все открывающие, кроме первого
        tags_to_check = ['b', 'i', 'u', 's']

        for tag in tags_to_check:
            pattern_open = f'<{tag}>'
            pattern_close = f'</{tag}>'

            # Считаем количество открывающих и закрывающих тегов
            open_count = text.count(pattern_open)
            close_count = text.count(pattern_close)

            # Если больше одного набора тегов, оставляем только один
            if open_count > 1:
                # Находим первое вхождение
                first_open = text.find(pattern_open)
                # Находим последнее закрывающее
                last_close = text.rfind(pattern_close)

                if first_open != -1 and last_close != -1:
                    # Оставляем только внешние теги
                    content = text[first_open + len(pattern_open):last_close]
                    # Убираем все внутренние теги этого типа
                    content = content.replace(
                        pattern_open, '').replace(
                        pattern_close, '')
                    text = text[:first_open] + \
                        f'<{tag}>{content}</{tag}>' + \
                        text[last_close + len(pattern_close):]

        # 3. Проверяем правильность закрытия тегов
        stack = []
        result = []
        i = 0

        while i < len(text):
            # Проверяем открывающий тег
            if text.startswith('<b>', i):
                if not stack or stack[-1] != 'b':  # Только если не вложенный
                    result.append('<b>')
                    stack.append('b')
                i += 3
            elif text.startswith('</b>', i):
                if stack and stack[-1] == 'b':
                    result.append('</b>')
                    stack.pop()
                i += 4
            elif text.startswith('<i>', i):
                if not stack or stack[-1] != 'i':  # Только если не вложенный
                    result.append('<i>')
                    stack.append('i')
                i += 3
            elif text.startswith('</i>', i):
                if stack and stack[-1] == 'i':
                    result.append('</i>')
                    stack.pop()
                i += 4
            else:
                result.append(text[i])
                i += 1

        # Закрываем незакрытые теги
        while stack:
            tag = stack.pop()
            result.append(f'</{tag}>')

        cleaned_text = ''.join(result)

        # 4. Экранируем оставшиеся символы (но не наши теги)
        return HtmlCleaner.escape_html(cleaned_text)


class AIService:
    def __init__(self):
        self.data_cleaner = DataCleaner(chunk_size=400, overlap=20)
        self.openrouter_client = None
        self.html_cleaner = HtmlCleaner()
        self.logger = logging.getLogger(__name__)

    async def initialize(self):
        """Инициализация сервиса"""
        await self.data_cleaner.initialize()
        # Инициализация клиента OpenRouter
        self.openrouter_client = OpenRouterClient(
            api_key=OPENROUTER_API_KEY,
            default_model=OPENROUTER_DEFAULT_MODEL
        )
        self.logger.info("DataCleaner и OpenRouterClient инициализированы")

    async def process_messages_with_cleaning(self, messages):
        """
        Обработка сообщений с очисткой данных
        Args:
            messages: Список сообщений (от новых к старым)

        Returns:
            tuple: (очищенные_сообщения, общий_маппинг, группы_сущностей)
        """
        formatted_messages = []
        all_mapping = {}
        all_ner_groups = set()

        # Если сообщения уже идут от новых к старым, оставляем как есть
        # Если нет - можно добавить: messages = list(reversed(messages))

        for i, msg in enumerate(messages):
            if msg.get('text'):
                sender = msg.get('from', {}).get('first_name', 'Пользователь')
                orig_text = msg['text']

                # Очищаем текст
                cleaned_result = await self.data_cleaner.clean_text(orig_text)
                cleaned_text = cleaned_result["cleaned_text"]

                # Сохраняем маппинги
                all_mapping.update(cleaned_result["mapping"])
                all_ner_groups.update(cleaned_result["ner_groups"])

                # Форматирование под HTML с порядковым номером
                # (по убыванию, так как сообщения от новых к старым)
                order = len(messages) - i
                formatted_messages.append(
                    f"<b>{sender}</b> (сообщение {order}): "
                    f"{self.html_cleaner.escape_html(cleaned_text)}"
                )

        return formatted_messages, all_mapping, list(all_ner_groups)

    async def summarize_text(self, messages):
        """Суммаризация текстовых сообщений с очисткой данных"""
        try:
            # Обрабатываем сообщения с очисткой
            formatted_messages, all_mapping, \
                all_ner_groups = await \
                self.process_messages_with_cleaning(messages)

            if not formatted_messages:
                return "Нет текстовых сообщений для суммаризации."

            system_prompt = """
Ты — помощник, который создаёт краткие и
информативные резюме обсуждений в Telegram.

**Важно:** в текстах могут встречаться специальные
метки вида `person_abc1234`, `phone_def4567` и подобные.
Они обозначают скрытую информацию:
- `person_xxxx` — скрытое имя человека;
- `phone_xxxx` — скрытый номер телефона;
- другие метки вида `type_xxxx` — иные
скрытые данные (адреса, email, ID и т. п.).
Не меняй их содержание(то есть, **не** меняй регистр типа
данных(person->PERSON), **не** меняй ID данных(abcdef->qwerty)
и т. п.)

При составлении резюме:
- не раскрывай и не интерпретируй содержимое меток;
- учитывай их как нейтральные идентификаторы
(например, «пользователь», «контакт», «объект»);
- сохраняй метки в исходном виде в выводе,
если они встречаются в контексте.

В ответе используй **только** следующие HTML‑теги (и никакие другие):
- `<b>` — для жирного текста (только на одном уровне, без вложенности);
- `<i>` — для курсива (только на одном уровне);
- `•` — для маркированных списков.

**Запрещено:**
- вкладывать теги друг в друга (`<b><b>текст</b></b>` — неправильно);
- использовать другие HTML‑теги;
- применять синтаксис Markdown (`**жирный**` или `*курсив*`).

**Правильный формат:**
```
<b>Заголовок</b>

• <b>Пункт 1</b>: Описание
• Пункт 2: Описание <i>с курсивом</i>
```

**Неправильный формат:**
- `&lt;b&gt;Заголовок&lt;/b&gt;` (не экранируй теги!);
- `<b><b>Вложенный жирный</b></b>` (не вкладывай теги!).

**Структура ответа:**
1. `<b>Основные темы обсуждения:</b>`
2. `<b>Ключевые решения:</b>`
3. `<b>Важные моменты:</b>`
4. `<b>Выводы:</b>` (здесь можно использовать `<i>` для выделения).

Говори на русском языке, будь краток и информативен.
Объём сообщения — до 1000 символов. """

            user_prompt = """
<b>Сообщения из чата:</b>

""" + "\n\n".join(formatted_messages) + """

<b>Задание:</b>
Создай краткое резюме обсуждения на русском языке,
используя ТОЛЬКО разрешенные HTML теги как указано выше.
"""

            api_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            # Получаем суммаризацию (на очищенных данных)
            summary = await self.openrouter_client.make_request(api_messages)
            cleaned_summary = self.html_cleaner.clean_html_response(summary)

            # Восстанавливаем оригинальные сущности в суммаризации
            if all_mapping:
                restored_summary = self.data_cleaner.restore_text(
                    cleaned_summary, all_mapping, all_ner_groups
                )

                # Проверяем восстановление
                verification = self.data_cleaner.verify_restoration(
                    cleaned_summary,
                    restored_summary,
                    all_mapping
                )

                self.logger.info(
                    f"Восстановление суммаризации: "
                    f"{verification['success_rate']:.1%} успешно"
                )

                return restored_summary

            return cleaned_summary

        except Exception as e:
            self.logger.error(f"Ошибка при суммаризации текста: {e}")
            return (
                "Произошла ошибка при создании резюме."
                " Пожалуйста, попробуйте позже."
            )

    async def analyze_topics(self, messages):
        """Анализ основных тем обсуждения с очисткой данных"""
        try:
            # Обрабатываем сообщения с очисткой
            formatted_messages, \
                all_mapping, \
                all_ner_groups = await \
                self.process_messages_with_cleaning(messages)

            if not formatted_messages:
                return "Нет текстовых сообщений для анализа тем."

            system_prompt = """
Ты — аналитик, который выявляет
основные темы и тренды в обсуждениях на русском языке.

**Важно:** в текстах могут встречаться специальные
метки вида `person_abc1234`, `phone_def4567` и подобные.
Они обозначают скрытую информацию:
- `person_xxxx` — скрытое имя человека;
- `phone_xxxx` — скрытый номер телефона;
- другие метки вида `type_xxxx` — иные
скрытые данные (адреса, email, ID и т. п.).
Не меняй их содержание(то есть, **не** меняй регистр типа
данных(person->PERSON), **не** меняй ID данных(abcdef->qwerty)
и т. п.)

При анализе:
- не раскрывай и не интерпретируй содержимое меток;
- учитывай их как нейтральные идентификаторы
(например, «пользователь», «контакт», «объект»);
- сохраняй метки в исходном виде в выводе,
если они встречаются в контексте.

В ответе используй **только** следующие HTML‑теги:
- `<b>` — для заголовков и выделения;
- `<i>` — для дополнительных комментариев;
- `•` — для маркированных списков.

**Правила оформления:**
- не вкладывай теги друг в друга;
- не экранируй теги (пиши `<b>`, а не `&lt;b&gt;`).

**Структурируй ответ так:**

```
<b>Основные темы обсуждения</b>
• Тема 1: <b>ключевое слово</b> с описанием
• Тема 2: описание

<b>Ключевые вопросы</b>
Вопрос 1
Вопрос 2

<b>Общее настроение</b>
<i>Описание настроения обсуждения</i>

<b>Активные участники</b>
• Участник 1: <i>роль или вклад</i>
• Участник 2: <i>роль или вклад</i>
```

Используй русский язык. Объём сообщения — до 1000 символов."""

            user_prompt = """
<b>Сообщения для анализа:</b>

""" + "\n\n".join(formatted_messages) + """

<b>Задание:</b>
Проанализируй эти сообщения и выдели
основные темы, вопросы, настроение и активных участников.
Используй ТОЛЬКО разрешенные HTML теги без вложенности.
"""

            api_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            # Получаем анализ тем (на очищенных данных)
            topics_analysis = await \
                self.openrouter_client.make_request(
                    api_messages, max_tokens=600
                )

            # Очищаем HTML ответ
            cleaned_analysis = self.html_cleaner.clean_html_response(
                topics_analysis
            )

            # Восстанавливаем оригинальные сущности
            if all_mapping:
                restored_analysis = self.data_cleaner.restore_text(
                    cleaned_analysis, all_mapping, all_ner_groups
                )

                # Проверяем восстановление
                verification = self.data_cleaner.verify_restoration(
                    cleaned_analysis,
                    restored_analysis,
                    all_mapping
                )

                self.logger.info(
                    f"Восстановление анализа: "
                    f"{verification['success_rate']:.1%} успешно"
                )

                return restored_analysis

            return cleaned_analysis

        except Exception as e:
            self.logger.error(f"Ошибка при анализе тем: {e}")
            return (
                "Произошла ошибка при анализе "
                "тем обсуждения. Пожалуйста, попробуйте позже."
            )

    async def export_chat_data(
            self, messages, format_type="text", return_raw=False):
        """
        Экспорт данных чата в различных форматах (как в ml.py)

        Args:
            messages: Список сообщений
            format_type: Формат экспорта (text, json, summary)
            return_raw: Если True, возвращает данные без обработки HTML

        Returns:
            В зависимости от формата:
            - text: строку для текстового файла
            - json: строку JSON
            - summary: HTML строку с резюме
        """
        try:
            if not messages:
                return "Нет сообщений для экспорта."

            if format_type == "json":
                # Экспорт в JSON с метаданными очистки
                cleaned_messages = []
                for msg in messages:
                    cleaned_msg = msg.copy()
                    if 'text' in cleaned_msg:
                        # Используем data_cleaner для очистки текста
                        cleaned_result = await \
                            self.data_cleaner.clean_text(cleaned_msg['text'])
                        cleaned_msg['text'] = cleaned_result["cleaned_text"]
                        cleaned_msg['cleaning_info'] = {
                            'mapping': cleaned_result['mapping'],
                            'ner_groups': cleaned_result.get('ner_groups', []),
                            'original_text': cleaned_result['original_text']
                        }
                    cleaned_messages.append(cleaned_msg)

                # Создаем полный JSON объект с метаданными
                export_data = {
                    'export_info': {
                        'export_date': datetime.now().isoformat(),
                        'message_count': len(cleaned_messages),
                        'format': 'json'
                    },
                    'messages': cleaned_messages,
                    'cleaning_statistics': {
                        'total_entities':
                        sum(len(m.get('cleaning_info', {}).get('mapping', {}))
                            for m in cleaned_messages if 'cleaning_info' in m),
                        'total_groups': len(set(
                            group for m in cleaned_messages
                            for group in
                            m.get('cleaning_info', {}).get('ner_groups', [])
                            if 'cleaning_info' in m
                        ))
                    }
                }

                # Используем кастомный сериализатор для datetime
                class DateTimeEncoder(json.JSONEncoder):
                    def default(self, obj):
                        if isinstance(obj, datetime):
                            return obj.isoformat()
                        return super().default(obj)

                json_output = json.dumps(
                    export_data,
                    ensure_ascii=False,
                    indent=2,
                    cls=DateTimeEncoder
                )

                if return_raw:
                    return json_output
                else:
                    # Создаем красивое форматирование для просмотра в Telegram
                    preview = "📊 Экспорт в JSON\n"
                    preview += f"Сообщений: {len(cleaned_messages)}\n"
                    preview += f"Размер: {len(json_output) / 1024:.1f} KB\n"

                    # Добавляем информацию об очистке
                    stats = export_data['cleaning_statistics']
                    preview += (f"Сущностей очищено: "
                                f"{stats['total_entities']}\n")
                    preview += f"Групп сущностей: {stats['total_groups']}\n"

                    preview += "\nПример первого сообщения:\n"
                    if cleaned_messages:
                        first_msg = cleaned_messages[0]
                        # Ограничиваем preview для Telegram
                        preview_msg = {
                            'from': first_msg.get('from', {}),
                            'text': (
                                first_msg.get('text', '')[:100] + '...'
                                if len(first_msg.get('text', '')) > 100
                                else first_msg.get('text', '')
                            ),
                            'date': first_msg.get('date', ''),
                            'cleaning_info': {
                                'entities_count': len(
                                    first_msg.get(
                                        'cleaning_info', {}
                                    ).get('mapping', {})
                                ),
                                'groups': first_msg.get(
                                    'cleaning_info', {}
                                ).get('ner_groups', [])[:3]
                            }
                        }
                        preview += json.dumps(
                            preview_msg,
                            ensure_ascii=False,
                            indent=2
                        )[:400] + "..."
                    return preview

            elif format_type == "text":
                # Экспорт в текстовом формате с восстановлением
                formatted_messages, \
                    all_mapping, \
                    all_ner_groups = await \
                    self.process_messages_with_cleaning(messages)

                # Восстанавливаем при экспорте
                text_output = []
                text_output.append("ЭКСПОРТ ЧАТА")
                text_output.append(
                    f"Дата: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                )
                text_output.append(f"Количество сообщений: {len(messages)}")
                text_output.append(f"Сущностей очищено: {len(all_mapping)}")
                text_output.append(f"Групп сущностей: {len(all_ner_groups)}")
                text_output.append("=" * 50)
                text_output.append("")

                for i, (msg, cleaned_msg) in enumerate(
                        zip(messages, formatted_messages), 1):
                    sender = msg.get(
                        'from', {}).get(
                        'first_name', 'Пользователь')
                    date = msg.get('date', '')

                    if date:
                        if isinstance(date, datetime):
                            date_str = date.strftime("%Y-%m-%d %H:%M:%S")
                        else:
                            date_str = str(date)
                    else:
                        date_str = "Дата неизвестна"

                    # Восстанавливаем сообщение
                    restored_msg = self.data_cleaner.restore_text(
                        cleaned_msg, all_mapping, all_ner_groups
                    )

                    text_output.append(f"[{i:03d}] {date_str}")
                    text_output.append(f"От: {sender}")
                    text_output.append(f"Текст: {restored_msg}")
                    text_output.append("-" * 40)

                text_output.append("")
                text_output.append("КОНЕЦ ЭКСПОРТА")

                full_text = "\n".join(text_output)

                if return_raw:
                    return full_text
                else:
                    # Превью для Telegram
                    preview = "📝 Экспорт в текстовом формате\n"
                    preview += f"Сообщений: {len(messages)}\n"
                    preview += f"Сущностей очищено: {len(all_mapping)}\n"
                    preview += f"Размер: {len(full_text) / 1024:.1f} KB\n"
                    preview += "\nПример:\n"
                    lines = full_text.split('\n')
                    preview += "\n".join(lines[:10]) + "\n..."
                    return preview

            elif format_type == "summary":
                # Создаем краткое резюме с HTML форматированием
                system_prompt = """
Создай краткое резюме на русском языке.

**Важно:** в текстах могут встречаться специальные
метки вида `person_abc1234`, `phone_def4567` и подобные.
Они обозначают скрытую информацию:
- `person_xxxx` — скрытое имя человека;
- `phone_xxxx` — скрытый номер телефона;
- другие метки вида `type_xxxx` — иные
скрытые данные (адреса, email, ID и т. п.).
Не меняй их содержание(то есть, **не** меняй регистр типа
данных(person->PERSON), **не** меняй ID данных(abcdef->qwerty)
и т. п.)

При составлении резюме:
- не раскрывай и не интерпретируй содержимое меток;
- учитывай их как нейтральные идентификаторы
(например, «пользователь», «контакт», «объект»);
- сохраняй метки в исходном виде в выводе,
если они встречаются в контексте.

В ответе используй **только** следующие HTML‑теги (без вложенности):
- `<b>` — для выделения;
- `<i>` — для курсива;
- `•` — для списков.

**Запрещено:**
- вкладывать теги друг в друга;
- использовать любые другие HTML‑теги;
- применять синтаксис Markdown.

**Правила оформления:**
- не экранируй теги (пиши `<b>`, а не `&lt;b&gt;`);
- соблюдай единообразие в использовании тегов.

**Рекомендуемая структура ответа:**
```
<b>Основная тема</b>
<i>Краткое описание сути обсуждения/текста</i>

<b>Ключевые моменты</b>
• Пункт 1
• Пункт 2
• Пункт 3

<b>Вывод</b>
<i>Итоговая мысль или рекомендация</i>
```

Будь краток и информативен. Объём сообщения — до 1000 символов."""

                formatted_messages, \
                    all_mapping, \
                    all_ner_groups = await \
                    self.process_messages_with_cleaning(messages)

                user_prompt = (
                    f"Создай краткое резюме"
                    f" для этих сообщений:\n\n"
                ) + "\n\n".join(formatted_messages)

                api_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]

                summary = await \
                    self.openrouter_client.make_request(
                        api_messages, max_tokens=400
                    )

                # Очищаем HTML ответ
                cleaned_summary = self.html_cleaner.clean_html_response(
                    summary
                )

                # Восстанавливаем оригинальные сущности
                if all_mapping:
                    restored_summary = self.data_cleaner.restore_text(
                        cleaned_summary, all_mapping, all_ner_groups
                    )
                else:
                    restored_summary = cleaned_summary

                # Удаляем все HTML-теги из финального текста
                text_without_tags = re.sub(r'<[^>]+>', '', restored_summary)

                # Также заменяем HTML-сущности
                text_without_tags = text_without_tags.replace(
                    '&lt;', '<'
                ).replace(
                    '&gt;', '>'
                ).replace(
                    '&amp;', '&'
                )
                text_without_tags = text_without_tags.replace(
                    '&quot;', '"'
                ).replace(
                    '&#39;', "'"
                )

                # Убираем лишние пробелы
                text_without_tags = re.sub(
                    r'\s+', ' ', text_without_tags
                ).strip()

                if return_raw:
                    return text_without_tags
                else:
                    # Для preview также показываем текст без HTML
                    tmp = messages[0].get('from', {}).get('id') \
                        if messages else 'N/A'
                    preview = "📋 Резюме чата\n\n"
                    preview += (f"• Сообщений проанализировано: "
                                f"{len(messages)}\n")
                    preview += (f"• Размер: "
                                f"{len(text_without_tags) / 1024:.1f} KB\n")
                    preview += f"• Чат ID: <code>{tmp}</code>\n\n"
                    preview += (
                        f"<b>Превью резюме:</b>"
                        f"\n{text_without_tags[:150]}..."
                    )

                    return preview
            else:
                return "Неподдерживаемый формат экспорта."

        except Exception as e:
            logging.error(
                f"Ошибка при экспорте данных чата: {e}",
                exc_info=True
            )
            return f"Произошла ошибка при экспорте данных: {str(e)[:200]}"
