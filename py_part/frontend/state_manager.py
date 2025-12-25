import json
import os
from typing import Dict, Any

class StateManager:
    """Класс для управления состоянием бота"""
    
    def __init__(self, state_file_path: str = "data/bot_state.json"):
        self.state_file_path = state_file_path
        self.state: Dict[str, Any] = self._load_state()
    
    def _load_state(self) -> Dict[str, Any]:
        """Загрузка состояния из файла"""
        if os.path.exists(self.state_file_path):
            try:
                with open(self.state_file_path, 'r', encoding='utf-8') as file:
                    return json.load(file)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Ошибка при загрузке состояния: {e}")
                return {}
        else:
            # Создаем директорию, если она не существует
            os.makedirs(os.path.dirname(self.state_file_path), exist_ok=True)
            return {}
    
    def _save_state(self) -> None:
        """Сохранение состояния в файл"""
        try:
            with open(self.state_file_path, 'w', encoding='utf-8') as file:
                json.dump(self.state, file, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"Ошибка при сохранении состояния: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Получение значения по ключу"""
        return self.state.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Установка значения по ключу"""
        self.state[key] = value
        self._save_state()
    
    def delete(self, key: str) -> None:
        """Удаление ключа"""
        if key in self.state:
            del self.state[key]
            self._save_state()
    
    def clear(self) -> None:
        """Очистка всего состояния"""
        self.state = {}
        self._save_state()