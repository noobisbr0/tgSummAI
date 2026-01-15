import asyncio
import hashlib
import time
import logging
import re
from typing import Dict, List, Set, Optional, Tuple, Any

# Импорты transformers
try:
    from transformers import AutoTokenizer
    from transformers import AutoModelForTokenClassification, pipeline
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    print("Предупреждение: transformers не установлен. "
          "Установите: pip install transformers torch")


class AsyncNERAnonymizer:
    """Асинхронный NER-анонимизатор текста"""

    def __init__(
        self,
        model_name: str = "stepanom/XLMRoberta-base-amazon-massive-NER",
        device: int = -1  # -1 для CPU, 0 для GPU
    ):
        """
        Инициализация анонимизатора
        """
        if not TRANSFORMERS_AVAILABLE:
            raise ImportError(
                "Для использования этого модуля установите transformers: "
                "pip install transformers torch"
            )
        self.model_name = model_name
        self.device = device
        self.initialized = False
        self.logger = logging.getLogger(__name__)
        self.model = None
        self.tokenizer = None
        self.nlp = None

    async def initialize(self):
        """Асинхронная инициализация модели"""
        if self.initialized:
            return
        self.logger.info(f"Загрузка модели {self.model_name}...")
        start_time = time.time()
        # Загружаем в отдельном потоке
        loop = asyncio.get_event_loop()

        def load_model():
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            self.model = (AutoModelForTokenClassification
                          .from_pretrained(self.model_name))
            self.nlp = pipeline(
                "ner",
                model=self.model,
                tokenizer=self.tokenizer,
                grouped_entities=True,
                device=self.device
            )
            return True

        await loop.run_in_executor(None, load_model)

        # Cold start
        warmup_text = "В городе Москва живет Иван Иванов."
        _ = self.nlp(warmup_text)

        self.initialized = True
        self.logger.info(f"Модель загружена за "
                         f"{time.time() - start_time:.2f} секунд")

    async def _run_ner(self, text: str) -> List[dict]:
        """
        Асинхронный запуск NER
        """
        if not self.initialized:
            await self.initialize()

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.nlp, text)

    @staticmethod
    def _generate_hash(word: str) -> str:
        """
        Генерация 7-значного хеша для слова
        """
        hash_input = word.strip()
        hash_object = hashlib.blake2b(hash_input.encode())
        seven_digit_hash = hash_object.hexdigest()[:7]
        return seven_digit_hash

    async def anonymize_text(self, text: str) \
            -> Tuple[str, Dict[str, str], Set[str]]:
        """
        Анонимизация текста

        Returns:
            tuple: (анонимизированный_текст,
                словарь_маппинга, группы_сущностей)
        """
        start_time = time.perf_counter()
        ner_results = await self._run_ner(text)
        ner_time = time.perf_counter() - start_time

        self.logger.debug(f"NER выполнен за {ner_time:.4f} секунд")

        # Сортируем результаты по позиции start (прямой порядок)
        ner_results = sorted(ner_results, key=lambda x: x['start'])

        data_dict = {}  # {hash: original_word}
        data_groups = set()  # группы сущностей

        # Первый проход: собираем данные и заменяем в тексте
        result_text = text
        offset = 0  # Смещение из-за замен

        for entity in ner_results:
            original_word = entity['word'].strip()
            entity_group = entity['entity_group']

            # Генерация хеша
            hash_digest = self._generate_hash(original_word)
            replacement = f"{entity_group}_{hash_digest}"

            # Сохраняем данные
            data_groups.add(entity_group)
            data_dict[hash_digest] = original_word

            # Определяем позиции для замены
            start_pos = entity['start'] + offset
            end_pos = entity['end'] + offset

            # Проверяем, что мы заменяем именно то, что ожидаем
            expected_text = result_text[start_pos:end_pos]
            if expected_text != original_word:
                self.logger.warning(f"Ожидали '{original_word}',"
                                    f" но в тексте '{expected_text}'")
                # Пытаемся найти правильную позицию
                if original_word in \
                        (result_text
                         [start_pos:start_pos + len(original_word) + 5]):
                    # Ищем точное совпадение рядом
                    found_pos = (result_text.find(original_word,
                                                  start_pos,
                                                  start_pos
                                                  + len(original_word)
                                                  + 5))
                    if found_pos != -1:
                        start_pos = found_pos
                        end_pos = found_pos + len(original_word)

            # Выполняем замену
            if start_pos < len(result_text) and end_pos <= len(result_text):
                result_text = (result_text[:start_pos]
                               + replacement
                               + result_text[end_pos:])
                offset += len(replacement) - (end_pos - start_pos)
            else:
                self.logger.error(f"Позиции {start_pos}:{end_pos} выходят"
                                  " за границы текста длиной "
                                  "{len(result_text)}")

        return result_text, data_dict, data_groups

    @staticmethod
    def restore_text_comprehensive(anonymized_text: str,
                                   data_dict: Dict[str, str],
                                   data_groups: Set[str]) -> str:
        """
        Комплексное восстановление сущностей
        Args:
            anonymized_text: Текст с заменами
            data_dict: Словарь {hash: original_word}
            data_groups: Множество групп сущностей
        Returns:
            Восстановленный текст
        """

        restored_text = anonymized_text

        # Ищем все возможные замены
        for hash_key, original_word in data_dict.items():
            for group in data_groups:
                replacement = f"{group}_{hash_key}"
                # Заменяем все вхождения
                restored_text = (restored_text
                                 .replace(replacement,
                                          original_word))

        return restored_text

    @staticmethod
    def test_restoration(original_text: str,
                         restored_text: str,
                         data_dict: Dict[str, str]) -> Dict[str, Any]:
        """
        Тестирование восстановления

        Returns:
            Словарь с результатами тестирования
        """
        success_count = 0
        failed = []

        for hash_key, original_word in data_dict.items():
            if original_word in restored_text:
                success_count += 1
            else:
                failed.append(original_word)

        is_perfect = restored_text == original_text

        return {
            "total_entities": len(data_dict),
            "restored": success_count,
            "failed": failed,
            "perfect_restoration": is_perfect,
            "success_rate": (success_count / len(data_dict)
                             if data_dict else 1.0)
        }
