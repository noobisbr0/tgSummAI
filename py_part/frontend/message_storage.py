import json
import os
import logging
from datetime import datetime
from typing import Dict, List, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class MessageStorage:
    """Класс для хранения сообщений в JSON файлах"""

    def __init__(self, storage_dir: str = "chats_data",
                 max_history_size: int = 1000):
        """
        Инициализация хранилища сообщений

        Args:
            storage_dir: Директория для хранения файлов с сообщениями
            max_history_size: Максимальное количество сообщений,
            сохраняемых для чата
        """
        self.storage_dir = Path(storage_dir)
        self.max_history_size = max_history_size
        self.storage_dir.mkdir(exist_ok=True)
        logger.info(
            f"MessageStorage инициализирован. Директория: {
                self.storage_dir}, Макс. размер истории: {max_history_size}")

    def _get_chat_file_path(self, chat_id: int) -> Path:
        """Получение пути к файлу чата"""
        return self.storage_dir / f"{chat_id}_messages.json"

    def load_messages(self, chat_id: int) -> List[Dict[str, Any]]:
        """
        Загрузка сообщений из файла

        Args:
            chat_id: ID чата

        Returns:
            Список сообщений
        """
        file_path = self._get_chat_file_path(chat_id)

        if not file_path.exists():
            logger.debug(f"Файл для чата {chat_id} не найден. Создаю новый.")
            return []

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                messages = json.load(f)

            logger.debug(
                f"Загружено {
                    len(messages)} сообщений для чата {chat_id}")
            return messages

        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"Ошибка при загрузке сообщений из {file_path}: {e}")
            return []

    def save_messages(self, chat_id: int,
                      messages: List[Dict[str, Any]]) -> bool:
        """
        Сохранение сообщений в файл

        Args:
            chat_id: ID чата
            messages: Список сообщений

        Returns:
            Успешность сохранения
        """
        file_path = self._get_chat_file_path(chat_id)

        try:
            # Создаем временный файл для безопасной записи
            temp_file = file_path.with_suffix('.tmp')

            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(
                    messages,
                    f,
                    ensure_ascii=False,
                    indent=2,
                    default=self._json_serializer)

            # Заменяем оригинальный файл временным
            temp_file.replace(file_path)

            logger.debug(
                f"Сохранено {
                    len(messages)} сообщений для чата {chat_id}")
            return True

        except IOError as e:
            logger.error(f"Ошибка при сохранении сообщений в {file_path}: {e}")
            return False

    def add_message(self, chat_id: int, message: Dict[str, Any]) -> bool:
        """
        Добавление одного сообщения в файл чата

        Args:
            chat_id: ID чата
            message: Сообщение для добавления

        Returns:
            Успешность добавления
        """
        # Загружаем существующие сообщения
        messages = self.load_messages(chat_id)

        messages.append(message)

        # Ограничиваем размер истории (сохраняем последние N сообщений)
        if len(messages) > self.max_history_size:
            messages = messages[-self.max_history_size:]

        # Сохраняем обратно
        return self.save_messages(chat_id, messages)

    def get_recent_messages(
            self, chat_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        """
        Получение последних сообщений из чата

        Args:
            chat_id: ID чата
            limit: Максимальное количество сообщений

        Returns:
            Последние сообщения (от старых к новым)
        """
        messages = self.load_messages(chat_id)

        # Возвращаем последние N сообщений
        recent_messages = messages[-limit:] if limit < len(
            messages) else messages

        logger.debug(
            f"Получено {
                len(recent_messages)} сообщений из чата {chat_id}")
        return recent_messages

    def get_messages_since(self, chat_id: int,
                           hours: int = 24) -> List[Dict[str, Any]]:
        """
        Получение сообщений за последние N часов

        Args:
            chat_id: ID чата
            hours: Количество часов

        Returns:
            Сообщения за последние N часов
        """
        messages = self.load_messages(chat_id)

        # Фильтруем сообщения
        cutoff_timestamp = datetime.now().timestamp() - (hours * 3600)

        recent_messages = [
            msg for msg in messages
            if self._get_message_timestamp(msg) >= cutoff_timestamp
        ]

        logger.debug(
            f"Получено {len(recent_messages)} сообщений"
            f" за последние {hours} часа из чата {chat_id}")
        return recent_messages

    def clear_chat_history(self, chat_id: int) -> bool:
        """
        Очистка истории чата

        Args:
            chat_id: ID чата

        Returns:
            Успешность очистки
        """
        file_path = self._get_chat_file_path(chat_id)

        if file_path.exists():
            try:
                file_path.unlink()
                logger.info(f"История чата {chat_id} очищена")
                return True
            except IOError as e:
                logger.error(f"Ошибка при очистке истории чата {chat_id}: {e}")
                return False
        return True

    def get_all_chat_ids(self) -> List[int]:
        """
        Получение списка всех чатов, для которых есть сохраненные сообщения
        TODO: Этот метод может быть неэффективным при большом количестве чатов.
        В будущем стоит рассмотреть асинхронный сбор или индексацию.

        Returns:
            Список ID чатов
        """
        chat_ids = []

        for file_path in self.storage_dir.glob("*_messages.json"):
            try:
                # Извлекаем ID чата из имени файла
                filename = file_path.stem  # удаляем расширение
                chat_id_str = filename.replace("_messages", "")
                chat_id = int(chat_id_str)
                chat_ids.append(chat_id)
            except (ValueError, AttributeError) as e:
                logger.warning(f"Некорректное имя файла: {file_path.name}")

        logger.debug(
            f"Найдено {
                len(chat_ids)} чатов с сохраненными сообщениями")
        return chat_ids

    def _get_message_timestamp(self, message: Dict[str, Any]) -> float:
        """Извлечение timestamp из сообщения"""
        if 'timestamp' in message:
            return message['timestamp']
        elif 'date' in message:
            if isinstance(message['date'], (int, float)):
                return float(message['date'])
            elif isinstance(message['date'], datetime):
                return message['date'].timestamp()
        return 0.0

    def _json_serializer(self, obj):
        """Сериализатор для JSON, обрабатывающий datetime"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"Type {type(obj)} not serializable")

    def get_statistics(self) -> Dict[str, Any]:
        """
        Получение статистики хранилища

        Returns:
            Словарь со статистикой
        """
        chat_ids = self.get_all_chat_ids()
        total_messages = 0
        chat_stats = {}

        for chat_id in chat_ids:
            messages = self.load_messages(chat_id)
            message_count = len(messages)
            total_messages += message_count
            chat_stats[chat_id] = {
                'message_count': message_count,
                'file_size': os.path.getsize(self._get_chat_file_path(chat_id))
                if self._get_chat_file_path(chat_id).exists()
                else 0
            }

        return {
            'total_chats': len(chat_ids),
            'total_messages': total_messages,
            'storage_dir': str(self.storage_dir),
            'chat_statistics': chat_stats
        }

    def get_recent_messages_reversed(
            self, chat_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        """
        Получение последних сообщений из чата в обратном порядке
        (от новых к старым)

        Args:
            chat_id: ID чата
            limit: Максимальное количество сообщений

        Returns:
            Последние сообщения в обратном порядке (от новых к старым)
        """
        messages = self.load_messages(chat_id)

        # Возвращаем последние N сообщений в обратном порядке
        recent_messages = messages[-limit:] if limit < len(
            messages) else messages
        recent_messages_reversed = list(reversed(recent_messages))

        logger.debug(
            f"Получено {len(recent_messages_reversed)} сообщений "
            f"в обратном порядке из чата {chat_id}"
        )
        return recent_messages_reversed
