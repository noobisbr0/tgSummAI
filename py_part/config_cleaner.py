# py_part/config_cleaner.py
import os

# Настройки DataCleaner
CLEANER_CONFIG = {
    # NER настройки
    "NER_MODEL": "stepanom/XLMRoberta-base-amazon-massive-NER",
    "NER_DEVICE": -1,  # -1 для CPU, 0 для GPU
    "NER_CHUNK_SIZE": 400,  # Размер чанка для обработки
    "NER_CHUNK_OVERLAP": 20,  # Перекрытие чанков
    
    # Hyperscan настройки
    "HYPERSCAN_ENABLED": True,
    
    # Кэширование
    "CACHE_ENABLED": True,
    "CACHE_MAX_SIZE": 1000,  # Максимальное количество кэшированных записей
    
    # Логирование
    "LOG_LEVEL": "INFO",
}