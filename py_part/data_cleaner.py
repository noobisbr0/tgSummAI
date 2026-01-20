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
    logging.warning(
        "semchunk not available. Install with: pip install semchunk")

# Try to import C++ hyperscan module from the new location
try:
    from cpp_module import hyperscan_module
    HYPERSCAN_AVAILABLE = True
    logging.info("Hyperscan module loaded successfully")
except ImportError as e:
    HYPERSCAN_AVAILABLE = False
    logging.warning(
        f"Hyperscan module not available: {e}."
        f" Try running: python cpp_module/build.py")


class DataCleaner:
    """Класс для очистки данных перед суммаризацией"""

    def __init__(self, chunk_size: int = 400, overlap: int = 20):
        self.logger = logging.getLogger(__name__)
        self.ner_anonymizer = None
        self.hyperscan_enabled = HYPERSCAN_AVAILABLE
        self.chunk_size = chunk_size
        self.overlap = overlap

        # Log available features
        self.logger.info(f"DataCleaner initialized with:")
        self.logger.info(
            f"  - Transformers NER: {'Available'
                                     if TRANSFORMERS_AVAILABLE
                                     else 'Not available'}")
        self.logger.info(
            f"  - Hyperscan: {'Available'
                              if HYPERSCAN_AVAILABLE else 'Not available'}")
        self.logger.info(
            f"  - Semchunk: {'Available'
                             if SEMCHUNK_AVAILABLE else 'Not available'}")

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
                self.logger.error(
                    f"Ошибка инициализации NER анонимизатора: {e}")
                self.ner_anonymizer = None
        else:
            self.logger.warning(
                "NER anonymizer not available (transformers not installed)")

    def split_text_with_semchunk(self, text: str) -> List[str]:
        """
        Разделение текста на чанки с помощью semchunk

        Args:
            text: Исходный текст

        Returns:
            Список чанков
        """
        if not SEMCHUNK_AVAILABLE:
            # Используем резервный метод
            return self._simple_split_text(text)

        try:
            # Создаем простой токенизатор, который считает слова
            def token_counter(text_chunk):
                return len(text_chunk.split())

            # Создаем chunker с нашим токенизатором
            chunker = semchunk.chunkerify(token_counter, self.chunk_size)

            # Разделяем текст на чанки с перекрытием
            chunks = chunker(text, overlap=self.overlap)
            
            # Фильтруем пустые чанки
            chunks = [chunk for chunk in chunks if chunk.strip()]
            
            self.logger.debug(
                f"Текст разделен на {len(chunks)} чанков с помощью semchunk")
            return chunks
            
        except Exception as e:
            self.logger.error(f"Ошибка semchunk: {e}")
            # Используем резервный метод
            return self._simple_split_text(text)

    def _simple_split_text(self, text: str) -> List[str]:
        """
        Простое резервное разделение текста на чанки
        
        Args:
            text: Исходный текст
            
        Returns:
            Список чанков
        """
        
        # Простое разделение по знакам препинания
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence.split())
            
            # Если добавление предложения превысит chunk_size, 
            # сохраняем текущий чанк и начинаем новый
            if current_length + sentence_length > self.chunk_size and current_chunk:
                chunks.append(' '.join(current_chunk))
                current_chunk = [sentence]
                current_length = sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length
        
        # Добавляем последний чанк
        if current_chunk:
            chunks.append(' '.join(current_chunk))
        
        self.logger.debug(
            f"Текст разделен на {len(chunks)} чанков (резервный метод)")
        return chunks


    async def clean_text(self, text: str) -> Dict[str, Any]:
        """
        Полная очистка текста с сохранением полных паттернов
        """
        self.logger.info(f"Начинаю очистку текста (длина: {len(text)})")

        # Инициализируем переменные со значениями по умолчанию
        ner_text = text
        ner_mapping = {}  # Теперь будет хранить {full_pattern: original_word}
        ner_groups = set()

        # Шаг 1: Очистка с помощью NER (если доступно)
        if TRANSFORMERS_AVAILABLE:
            try:
                (ner_text,
                    ner_mapping,
                    ner_groups) = await self.clean_text_with_ner(text)
                self.logger.info(f"NER обработка завершена: "
                                 f"{len(ner_mapping)} сущностей")
            except Exception as e:
                self.logger.error(f"Ошибка при NER обработке: {e}")
                ner_text = text
                ner_mapping = {}
                ner_groups = set()
        else:
            self.logger.info(
                "NER обработка пропущена (transformers не установлен)")

        # Шаг 2: Очистка с помощью Hyperscan
        (final_text,
         hyperscan_mapping) = self.clean_text_with_hyperscan(ner_text)

        # Объединяем маппинги (теперь они уже содержат полные паттерны)
        total_mapping = {**ner_mapping, **hyperscan_mapping}

        return {
            "cleaned_text": final_text,
            "original_text": text,
            "mapping": total_mapping,  # {full_pattern: original_word}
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

    async def clean_text_with_ner(
            self, text: str) -> Tuple[str, Dict[str, str], set]:
        """
        Очистка текста с помощью NER анонимизатора
        Возвращает маппинг с полными паттернами
        """
        if not self.ner_anonymizer:
            return text, {}, set()

        try:
            chunks = self.split_text_with_semchunk(text)
            self.logger.info(
                f"Текст разделен на {len(chunks)} чанков для NER обработки")

            cleaned_chunks = []
            total_mapping = {}  # {full_pattern: original_word}
            total_groups = set()

            for i, chunk in enumerate(chunks):
                if len(chunk.strip()) < 5:
                    cleaned_chunks.append(chunk)
                    continue

                try:
                    # Анонимизируем чанк
                    anonymized_chunk, chunk_mapping, chunk_groups = \
                        await self.ner_anonymizer.anonymize_text(chunk)
                    cleaned_chunks.append(anonymized_chunk)

                    # Объединяем маппинги (уже содержат полные паттерны)
                    total_mapping.update(chunk_mapping)
                    total_groups.update(chunk_groups)

                    self.logger.debug(
                        f"Чанк {i + 1}/{len(chunks)} обработан:"
                        f" {len(chunk_mapping)} сущностей")

                except Exception as e:
                    self.logger.warning(f"Ошибка при обработке чанка {i}: {e}")
                    cleaned_chunks.append(chunk)

            cleaned_text = ' '.join(cleaned_chunks)
            self.logger.info(
                f"NER обработка завершена: "
                f"{len(total_mapping)} сущностей, {len(total_groups)} групп")

            return cleaned_text, total_mapping, total_groups

        except Exception as e:
            self.logger.error(f"Ошибка при NER очистке текста: {e}")
            return text, {}, set()

    def clean_text_with_hyperscan(
            self, text: str) -> Tuple[str, Dict[str, str]]:
        """
        Очистка текста с помощью Hyperscan
        Возвращает маппинг с полными паттернами
        """
        if not self.hyperscan_enabled:
            self.logger.warning("Hyperscan не доступен, пропускаем обработку")
            return text, {}

        try:
            words = re.findall(r'\b\w+\b', text)

            if not words:
                return text, {}

            results = hyperscan_module.hyperscan_process(len(words), words)

            hyperscan_mapping = {}  # {full_pattern: original_word}
            cleaned_text = text

            for original_word, processed_word in zip(words, results):
                if processed_word != original_word and '_' in processed_word:
                    # Это маскированное слово, сохраняем полный паттерн
                    hyperscan_mapping[processed_word] = original_word

                    # Заменяем в тексте
                    cleaned_text = cleaned_text.replace(
                        original_word, processed_word, 1)

            self.logger.info(
                f"Hyperscan обработка завершена: {len(hyperscan_mapping)}"
                " сущностей")

            return cleaned_text, hyperscan_mapping

        except Exception as e:
            self.logger.error(f"Ошибка при Hyperscan очистке текста: {e}")
            return text, {}

    @staticmethod
    def restore_text(cleaned_text: str, mapping: Dict[str, str], ner_groups: List[str]) -> str:
        """
        Восстановление очищенного текста

        Args:
            cleaned_text: Очищенный текст с паттернами
            mapping: Словарь {полный_паттерн: оригинальное_слово}
            ner_groups: Группы NER (оставлено для совместимости)

        Returns:
            Восстановленный текст
        """
        if not mapping:
            return cleaned_text

        restored_text = cleaned_text

        # Сортируем паттерны по убыванию длины
        # Это важно для предотвращения конфликтов при замене
        sorted_patterns = sorted(mapping.items(),
                                 key=lambda x: len(x[0]),
                                 reverse=True)

        # Выполняем замены
        for pattern, original_word in sorted_patterns:
            if pattern in restored_text:
                restored_text = restored_text.replace(pattern, original_word)

        return restored_text

    @staticmethod
    def verify_restoration(original_text: str, restored_text: str,
                           mapping: Dict[str, str]) -> Dict[str, Any]:
        """
        Проверка восстановления
        """
        success_count = 0
        failed_entities = []

        for pattern, original_word in mapping.items():
            if original_word in restored_text:
                success_count += 1
            else:
                failed_entities.append({
                    'pattern': pattern,
                    'original': original_word
                })

        is_perfect = restored_text == original_text

        return {
            "perfect_restoration": is_perfect,
            "total_entities": len(mapping),
            "restored_entities": success_count,
            "failed_entities": failed_entities,
            "success_rate": success_count / len(mapping) if mapping else 1.0
        }
