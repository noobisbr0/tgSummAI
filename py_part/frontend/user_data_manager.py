# user_data_manager.py
import json
import os
import logging
from typing import Dict, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

class UserDataManager:
    """Менеджер для хранения данных пользователей (user_id -> chat_id)"""
    
    def __init__(self, data_file: str = "data/users_data.json"):
        """
        Инициализация менеджера пользователей
        
        Args:
            data_file: Путь к файлу с данными пользователей
        """
        self.data_file = Path(data_file)
        self.data_file.parent.mkdir(exist_ok=True)
        self.user_data: Dict[str, int] = self._load_data()
        logger.info(f"UserDataManager инициализирован. Файл: {self.data_file}")
    
    def _load_data(self) -> Dict[str, int]:
        """Загрузка данных из файла"""
        if self.data_file.exists():
            try:
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                logger.debug(f"Загружено {len(data)} записей пользователей")
                return data
            except (json.JSONDecodeError, IOError) as e:
                logger.error(f"Ошибка при загрузке данных пользователей: {e}")
                return {}
        else:
            logger.info("Файл данных пользователей не найден. Создаю новый.")
            return {}
    
    def _save_data(self) -> None:
        """Сохранение данных в файл"""
        try:
            # Создаем временный файл для безопасной записи
            temp_file = self.data_file.with_suffix('.tmp')
            
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(self.user_data, f, ensure_ascii=False, indent=2)
            
            # Заменяем оригинальный файл временным
            temp_file.replace(self.data_file)
            
            logger.debug(f"Сохранено {len(self.user_data)} записей пользователей")
            
        except IOError as e:
            logger.error(f"Ошибка при сохранении данных пользователей: {e}")
    
    def add_user(self, user_id: int, chat_id: int) -> None:
        """
        Добавление/обновление данных пользователя
        
        Args:
            user_id: ID пользователя
            chat_id: ID приватного чата с пользователем
        """
        user_id_str = str(user_id)
        
        # Проверяем, не изменился ли chat_id
        if user_id_str in self.user_data and self.user_data[user_id_str] != chat_id:
            logger.info(f"Обновлен chat_id для пользователя {user_id}: {self.user_data[user_id_str]} -> {chat_id}")
        
        self.user_data[user_id_str] = chat_id
        self._save_data()
        logger.debug(f"Добавлен пользователь {user_id} -> chat_id {chat_id}")
    
    def get_user_chat_id(self, user_id: int) -> Optional[int]:
        """
        Получение chat_id пользователя
        
        Args:
            user_id: ID пользователя
            
        Returns:
            ID приватного чата или None, если пользователь не найден
        """
        user_id_str = str(user_id)
        return self.user_data.get(user_id_str)
    
    def user_exists(self, user_id: int) -> bool:
        """
        Проверка существования пользователя
        
        Args:
            user_id: ID пользователя
            
        Returns:
            True если пользователь существует
        """
        return str(user_id) in self.user_data
    
    def remove_user(self, user_id: int) -> bool:
        """
        Удаление пользователя
        
        Args:
            user_id: ID пользователя
            
        Returns:
            True если пользователь удален
        """
        user_id_str = str(user_id)
        if user_id_str in self.user_data:
            del self.user_data[user_id_str]
            self._save_data()
            logger.info(f"Удален пользователь {user_id}")
            return True
        return False
    
    def get_all_users(self) -> Dict[str, int]:
        """Получение всех пользователей"""
        return self.user_data.copy()
    
    def get_statistics(self) -> Dict[str, any]:
        """Получение статистики"""
        return {
            "total_users": len(self.user_data),
            "data_file": str(self.data_file),
            "file_size": self.data_file.stat().st_size if self.data_file.exists() else 0
        }
