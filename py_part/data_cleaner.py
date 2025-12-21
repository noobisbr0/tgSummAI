# data_cleaner.py - Update the import section
import asyncio
import logging
import re
from typing import Dict, List, Any, Tuple

# Try to import transformers-based NER
try:
    from ner_anonymizer import AsyncNERAnonymizer
    TRANSFORMERS_AVAILABLE = True
except ImportError as e:
    TRANSFORMERS_AVAILABLE = False
    logging.warning(f"NER anonymizer not available: {e}")

# Try to import semchunk
try:
    import semchunk
    SEMCHUNK_AVAILABLE = True
except ImportError:
    SEMCHUNK_AVAILABLE = False
    logging.warning("semchunk not available. Install with: pip install semchunk")

# Try to import C++ hyperscan module from the new location
try:
    from cpp_module import hyperscan_module
    HYPERSCAN_AVAILABLE = True
    logging.info("Hyperscan module loaded successfully")
except ImportError as e:
    HYPERSCAN_AVAILABLE = False
    logging.warning(f"Hyperscan module not available: {e}. Try running: python cpp_module/build.py")

class DataCleaner:
    """Класс для очистки данных перед суммаризацией (как в ml.py)"""
    
    def __init__(self, chunk_size: int = 400, overlap: int = 20):
        self.logger = logging.getLogger(__name__)
        self.ner_anonymizer = None
        self.hyperscan_enabled = HYPERSCAN_AVAILABLE
        self.chunk_size = chunk_size
        self.overlap = overlap
        
        # Log available features
        self.logger.info(f"DataCleaner initialized with:")
        self.logger.info(f"  - Transformers NER: {'Available' if TRANSFORMERS_AVAILABLE else 'Not available'}")
        self.logger.info(f"  - Hyperscan: {'Available' if HYPERSCAN_AVAILABLE else 'Not available'}")
        self.logger.info(f"  - Semchunk: {'Available' if SEMCHUNK_AVAILABLE else 'Not available'}")
    
    async def initialize(self):
        """Инициализация компонентов"""
        if TRANSFORMERS_AVAILABLE:
            try:
                # Инициализируем NER анонимизатор
                self.ner_anonymizer = AsyncNERAnonymizer(
                    model_name="stepanom/XLMRoberta-base-amazon-massive-NER"
                )
                await self.ner_anonymizer.initialize()
                self.logger.info("NER анонимизатор инициализирован")
            except Exception as e:
                self.logger.error(f"Ошибка инициализации NER анонимизатора: {e}")
                self.ner_anonymizer = None
        else:
            self.logger.warning("NER anonymizer not available (transformers not installed)")
    
    def split_text_with_semchunk(self, text: str) -> List[str]:
        """
        Разделение текста на чанки с помощью semchunk (до 512 токенов)
        
        Args:
            text: Исходный текст
            
        Returns:
            Список чанков
        """
        if SEMCHUNK_AVAILABLE:
            try:
                # Используем semchunk для разделения
                chunks = semchunk.chunk(text, self.chunk_size, self.overlap)
                self.logger.debug(f"Текст разделен на {len(chunks)} чанков с помощью semchunk")
                return chunks
            except Exception as e:
                self.logger.error(f"Ошибка semchunk: {e}")
        
        # Fallback: простое разделение по предложениям
        sentences = re.split(r'(?<=[.!?])\s+', text)
        chunks = []
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence.split())
            if current_length + sentence_length > self.chunk_size:
                if current_chunk:
                    chunks.append(' '.join(current_chunk))
                current_chunk = [sentence]
                current_length = sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length
        
        if current_chunk:
            chunks.append(' '.join(current_chunk))
        
        self.logger.debug(f"Текст разделен на {len(chunks)} чанков (fallback метод)")
        return chunks
    
    async def clean_text_with_ner(self, text: str) -> Tuple[str, Dict[str, str], set]:
        """
        Очистка текста с помощью NER анонимизатора
        
        Args:
            text: Исходный текст
            
        Returns:
            tuple: (очищенный_текст, словарь_маппинга, группы_сущностей)
        """
        if not self.ner_anonymizer:
            return text, {}, set()
        
        try:
            # Разделяем текст на чанки
            chunks = self.split_text_with_semchunk(text)
            self.logger.info(f"Текст разделен на {len(chunks)} чанков для NER обработки")
            
            # Обрабатываем каждый чанк
            cleaned_chunks = []
            total_mapping = {}
            total_groups = set()
            
            for i, chunk in enumerate(chunks):
                if len(chunk.strip()) < 5:  # Пропускаем очень короткие чанки
                    cleaned_chunks.append(chunk)
                    continue
                    
                try:
                    # Анонимизируем чанк
                    anonymized_chunk, chunk_mapping, chunk_groups = await self.ner_anonymizer.anonymize_text(chunk)
                    cleaned_chunks.append(anonymized_chunk)
                    
                    # Объединяем маппинги
                    for hash_key, word in chunk_mapping.items():
                        total_mapping[hash_key] = word
                    
                    total_groups.update(chunk_groups)
                    
                    self.logger.debug(f"Чанк {i+1}/{len(chunks)} обработан: {len(chunk_mapping)} сущностей")
                    
                except Exception as e:
                    self.logger.warning(f"Ошибка при обработке чанка {i}: {e}")
                    cleaned_chunks.append(chunk)  # Оставляем исходный чанк при ошибке
            
            # Объединяем обработанные чанки
            cleaned_text = ' '.join(cleaned_chunks)
            
            self.logger.info(f"NER обработка завершена: {len(total_mapping)} сущностей, {len(total_groups)} групп")
            
            return cleaned_text, total_mapping, total_groups
            
        except Exception as e:
            self.logger.error(f"Ошибка при NER очистке текста: {e}")
            return text, {}, set()
    
    def clean_text_with_hyperscan(self, text: str) -> Tuple[str, Dict[str, str]]:
        """
        Очистка текста с помощью Hyperscan
        
        Args:
            text: Исходный текст
            
        Returns:
            tuple: (очищенный_текст, словарь_маппинга)
        """
        if not self.hyperscan_enabled:
            self.logger.warning("Hyperscan не доступен, пропускаем обработку")
            return text, {}
        
        try:
            # Извлекаем слова из текста
            words = re.findall(r'\b\w+\b', text)
            
            if not words:
                return text, {}
            
            # Обрабатываем слова через hyperscan
            results = hyperscan_module.hyperscan_process(len(words), words)
            
            # Создаем маппинг и заменяем слова в тексте
            hyperscan_mapping = {}
            cleaned_text = text
            
            # Заменяем слова в тексте
            for original_word, processed_word in zip(words, results):
                if processed_word != original_word and '_' in processed_word:
                    # Это маскированное слово
                    # Извлекаем хэш из processed_word (формат: group_hash)
                    parts = processed_word.split('_')
                    if len(parts) >= 2:
                        hash_part = parts[-1]  # Последняя часть - хэш
                        hyperscan_mapping[hash_part] = original_word
                        
                        # Заменяем в тексте
                        # Используем замену только первого вхождения, чтобы не сбить позиции
                        cleaned_text = cleaned_text.replace(original_word, processed_word, 1)
            
            self.logger.info(f"Hyperscan обработка завершена: {len(hyperscan_mapping)} сущностей")
            
            return cleaned_text, hyperscan_mapping
            
        except Exception as e:
            self.logger.error(f"Ошибка при Hyperscan очистке текста: {e}")
            return text, {}
    
    async def clean_text(self, text: str) -> Dict[str, Any]:
        """
        Полная очистка текста
        
        Args:
            text: Исходный текст
            
        Returns:
            Словарь с результатами очистки
        """
        self.logger.info(f"Начинаю очистку текста (длина: {len(text)})")
        
        # Шаг 1: Очистка с помощью NER (если доступно)
        if TRANSFORMERS_AVAILABLE:
            ner_text, ner_mapping, ner_groups = await self.clean_text_with_ner(text)
        else:
            ner_text = text
            ner_mapping = {}
            ner_groups = set()
            self.logger.info("NER обработка пропущена (transformers не установлен)")
        
        # Шаг 2: Очистка с помощью Hyperscan (если доступно)
        final_text, hyperscan_mapping = self.clean_text_with_hyperscan(ner_text)
        
        # Объединяем маппинги
        total_mapping = {**ner_mapping, **hyperscan_mapping}
        
        return {
            "cleaned_text": final_text,
            "original_text": text,
            "mapping": total_mapping,
            "ner_mapping": ner_mapping,
            "hyperscan_mapping": hyperscan_mapping,
            "ner_groups": list(ner_groups),
            "ner_processed": len(ner_mapping) > 0,
            "hyperscan_processed": len(hyperscan_mapping) > 0,
            "total_entities": len(total_mapping),
            "features_available": {
                "transformers": TRANSFORMERS_AVAILABLE,
                "hyperscan": HYPERSCAN_AVAILABLE
            }
        }
    
    @staticmethod
    def restore_text(cleaned_text: str, mapping: Dict[str, str], ner_groups: List[str]) -> str:
        """
        Восстановление очищенного текста (как в ml.py)
        
        Args:
            cleaned_text: Очищенный текст
            mapping: Объединенный словарь маппинга {hash: original_word}
            ner_groups: Группы NER сущностей
            
        Returns:
            Восстановленный текст
        """
        restored_text = cleaned_text
        
        # Создаем все возможные замены
        replacements = {}
        for hash_key, original_word in mapping.items():
            # Для NER сущностей: group_hash
            for group in ner_groups:
                pattern = f"{group}_{hash_key}"
                replacements[pattern] = original_word
            
            # Для Hyperscan сущностей: ищем любые паттерны с этим хэшем
            # Паттерн: что-то_hash
            import re
            hyperscan_patterns = re.findall(rf'[a-zA-Z_]+_{hash_key}\b', restored_text)
            for pattern in hyperscan_patterns:
                replacements[pattern] = original_word
        
        # Заменяем от самых длинных паттернов к коротким
        sorted_patterns = sorted(replacements.keys(), key=len, reverse=True)
        
        for pattern in sorted_patterns:
            original_word = replacements[pattern]
            restored_text = restored_text.replace(pattern, original_word)
        
        return restored_text
    
    @staticmethod
    def verify_restoration(original_text: str, restored_text: str, mapping: Dict[str, str]) -> Dict[str, Any]:
        """
        Проверка восстановления (как в ml.py)
        
        Args:
            original_text: Оригинальный текст
            restored_text: Восстановленный текст
            mapping: Словарь маппинга
            
        Returns:
            Результаты проверки
        """
        success_count = 0
        failed_entities = []
        
        for hash_key, original_word in mapping.items():
            if original_word in restored_text:
                success_count += 1
            else:
                failed_entities.append(original_word)
        
        is_perfect = restored_text == original_text
        
        result = {
            "perfect_restoration": is_perfect,
            "total_entities": len(mapping),
            "restored_entities": success_count,
            "failed_entities": failed_entities,
            "success_rate": success_count / len(mapping) if mapping else 1.0
        }
        
        if not is_perfect:
            # Находим различия
            for i, (orig_char, rest_char) in enumerate(zip(original_text, restored_text)):
                if orig_char != rest_char:
                    result["first_difference"] = {
                        "position": i,
                        "original_char": orig_char,
                        "restored_char": rest_char
                    }
                    break
            if len(original_text) != len(restored_text):
                result["length_difference"] = {
                    "original": len(original_text),
                    "restored": len(restored_text)
                }
        
        return result