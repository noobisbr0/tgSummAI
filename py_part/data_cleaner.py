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
        Разделение текста на чанки с помощью semchunk (до 512 токенов)

        Args:
            text: Исходный текст

        Returns:
            Список чанков
        """
        if SEMCHUNK_AVAILABLE:
            try:
                chunks = semchunk.chunk(text, self.chunk_size, self.overlap)
                self.logger.debug(
                    f"Текст разделен на {len(chunks)}"
                    " чанков с помощью semchunk")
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

        self.logger.debug(
            f"Текст разделен на {len(chunks)} чанков (fallback метод)")
        return chunks

    async def clean_text_with_ner(
            self, text: str) -> Tuple[str, Dict[str, str], set]:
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
            self.logger.info(
                f"Текст разделен на {len(chunks)} чанков для NER обработки")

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
                    anonymized_chunk, chunk_mapping, chunk_groups = \
                        await self.ner_anonymizer.anonymize_text(chunk)
                    cleaned_chunks.append(anonymized_chunk)

                    # Объединяем маппинги
                    for hash_key, word in chunk_mapping.items():
                        total_mapping[hash_key] = word

                    total_groups.update(chunk_groups)

                    self.logger.debug(
                        f"Чанк {i + 1}/{len(chunks)} обработан:"
                        f" {len(chunk_mapping)} сущностей")

                except Exception as e:
                    self.logger.warning(f"Ошибка при обработке чанка {i}: {e}")
                    # Оставляем исходный чанк при ошибке
                    cleaned_chunks.append(chunk)

            # Объединяем обработанные чанки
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
                        # Используем замену только первого вхождения, чтобы не
                        # сбить позиции
                        cleaned_text = cleaned_text.replace(
                            original_word, processed_word, 1)

            self.logger.info(
                f"Hyperscan обработка завершена: {len(hyperscan_mapping)}"
                " сущностей")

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

        # Инициализируем переменные со значениями по умолчанию
        ner_text = text
        ner_mapping = {}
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
                # В случае ошибки используем исходный текст и пустые маппинги
                ner_text = text
                ner_mapping = {}
                ner_groups = set()
        else:
            self.logger.info(
                "NER обработка пропущена (transformers не установлен)")

        # Шаг 2: Очистка с помощью Hyperscan
        (final_text,
         hyperscan_mapping) = self.clean_text_with_hyperscan(ner_text)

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
    def restore_text(cleaned_text: str,
                     mapping: Dict[str, str], ner_groups: List[str]) -> str:
        """
        Восстановление очищенного текста (улучшенная версия)

        Args:
            cleaned_text: Очищенный текст
            mapping: Объединенный словарь маппинга {hash: original_word}
            ner_groups: Группы NER сущностей

        Returns:
            Восстановленный текст
        """
        restored_text = cleaned_text

        replacements = {}

        for hash_key, original_word in mapping.items():
            # Для NER сущностей: {group}_{hash}
            for group in ner_groups:
                pattern = f"{group}_{hash_key}"
                replacements[pattern] = original_word

            # Для Hyperscan сущностей: ищем любые паттерны с этим хэшем
            # Паттерн может быть в разных форматах:
            patterns_to_check = [
                f"{hash_key}",  # Просто хеш
                f"_{hash_key}",  # Хеш с подчеркиванием
                f"{hash_key}_",  # Хеш с подчеркиванием после
            ]

            # Также проверяем комбинированные паттерны
            # Ищем паттерны типа "number_len_3_7371068-number_len_3_9c4df2d"
            combined_patterns = re.findall(
                rf'[a-zA-Z_]+_{hash_key}[-\w]*', restored_text)
            for pattern in combined_patterns:
                replacements[pattern] = original_word

        # Сначала заменяем сложные комбинированные паттерны
        complex_patterns = []
        for pattern in replacements.keys():
            if '-' in pattern or len(pattern.split('_')) > 2:
                complex_patterns.append(pattern)

        # Сортируем от самых сложных к простым
        complex_patterns.sort(key=lambda x: (-len(x), x))

        for pattern in complex_patterns:
            original_word = replacements[pattern]
            # Заменяем весь паттерн
            restored_text = restored_text.replace(pattern, original_word)

        # Затем заменяем простые паттерны
        simple_patterns = [
            p for p in replacements.keys() if p not in complex_patterns]
        simple_patterns.sort(key=len, reverse=True)

        for pattern in simple_patterns:
            if pattern not in complex_patterns:  # Убедимся, что еще не заменен
                original_word = replacements[pattern]
                # Ищем паттерн как отдельное слово или часть сложного паттерна
                restored_text = re.sub(
                    rf'\b{re.escape(pattern)}\b', original_word, restored_text)

        # Специальная обработка для паттернов с дефисами
        # Пример: "number_len_3_7371068-number_len_3_9c4df2d"
        for hash_key, original_word in mapping.items():
            # Ищем паттерны, где наш хеш является частью составного выражения
            pattern = re.compile(
                rf'([a-zA-Z_]+)_{re.escape(hash_key)}(?:[-\w]+)?')
            matches = pattern.finditer(restored_text)

            for match in matches:
                matched_text = match.group(0)
                # Если это составной паттерн, пробуем разобрать его
                if '-' in matched_text:
                    # Разбиваем по дефисам
                    parts = matched_text.split('-')
                    for part in parts:
                        # Проверяем, содержит ли часть наш хеш
                        if hash_key in part:
                            # Извлекаем чистый хеш из части
                            part_hash = part.split(
                                '_')[-1] if '_' in part else part
                            if part_hash in mapping:
                                restored_text = restored_text.replace(
                                    part, mapping[part_hash])

        return restored_text

    @staticmethod
    def verify_restoration(original_text: str, restored_text: str,
                           mapping: Dict[str, str]) -> Dict[str, Any]:
        """
        Проверка восстановления (улучшенная версия)

        Args:
            original_text: Оригинальный текст (после очистки, с заменами)
            restored_text: Восстановленный текст
            mapping: Словарь маппинга

        Returns:
            Результаты проверки
        """
        success_count = 0
        failed_entities = []
        partially_restored = []

        for hash_key, original_word in mapping.items():
            # Проверяем разные формы
            found = False
            patterns_to_check = [
                original_word,  # Прямое вхождение
                original_word.lower(),  # В нижнем регистре
                original_word.upper(),  # В верхнем регистре
                original_word.capitalize(),  # С заглавной буквы
            ]

            for pattern in patterns_to_check:
                if pattern in restored_text:
                    found = True
                    break

            # Также проверяем частичные совпадения
            if not found:
                # Проверяем, не разбито ли слово
                words_in_original = original_word.split()
                if len(words_in_original) > 1:
                    # Если исходное слово состоит из нескольких слов
                    all_found = all(any(word_part in
                                        restored_text for
                                        word_part in w.split())
                                    for w in words_in_original)
                    if all_found:
                        found = True
                        partially_restored.append(original_word)

            if found:
                success_count += 1
            else:
                failed_entities.append({
                    'hash': hash_key,
                    'original': original_word,
                    'search_patterns': patterns_to_check
                })

        is_perfect = restored_text == original_text

        result = {
            "perfect_restoration": is_perfect,
            "total_entities": len(mapping),
            "restored_entities": success_count,
            "partially_restored": partially_restored,
            "failed_entities": failed_entities,
            "success_rate": success_count / len(mapping) if mapping else 1.0
        }

        # Детальный анализ различий
        if not is_perfect:
            # Находим различия символов
            min_len = min(len(original_text), len(restored_text))
            for i in range(min_len):
                if original_text[i] != restored_text[i]:
                    result["first_difference"] = {
                        "position": i,
                        "original_char": original_text[i],
                        "restored_char": restored_text[i],
                        "context": {
                            "original_context":
                            (original_text[max(0, i - 10):
                                           min(len(original_text), i + 10)]),
                            "restored_context":
                            (restored_text[max(0, i - 10):
                                           min(len(restored_text), i + 10)])
                        }
                    }
                    break

            if len(original_text) != len(restored_text):
                result["length_difference"] = {
                    "original": len(original_text),
                    "restored": len(restored_text)
                }

            # Ищем незамененные паттерны
            import re
            unmatched_patterns = re.findall(
                r'[a-zA-Z]+_[a-f0-9]{7}', restored_text)
            if unmatched_patterns:
                result["unmatched_patterns"] = list(set(unmatched_patterns))

        return result
