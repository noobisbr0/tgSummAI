# py_part/frontend/config.py
import os
import re
from pathlib import Path

def load_config():
    """Загрузка конфигурации из sumBot.conf (простой формат ключ=значение)"""
    # Ищем файл конфигурации
    config_paths = [
        Path("sumBot.conf"),  # В корне проекта
        Path("py_part/frontend/sumBot.conf"),  # В папке frontend
        Path.home() / ".config" / "sumBot.conf",  # В домашней директории
        Path("/etc/sumBot.conf"),  # В системной директории
    ]
    
    config_file = None
    for path in config_paths:
        if path.exists():
            config_file = path
            print(f"📁 Найден файл конфигурации: {path}")
            break
    
    if not config_file:
        raise FileNotFoundError(
            "Файл конфигурации sumBot.conf не найден.\n"
            "Создайте его с помощью: python setup-config.py"
        )
    
    # Читаем как простой файл с переменными
    config_dict = {}
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Регулярное выражение для поиска ключ=значение
        # Поддерживает значения с # внутри (если # не в начале строки)
        pattern = r'^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*(?:#.*)?$'
        
        for line in content.split('\n'):
            line = line.strip()
            # Пропускаем комментарии и пустые строки
            if not line or line.startswith('#'):
                continue
            
            match = re.match(pattern, line)
            if match:
                key = match.group(1).strip()
                value = match.group(2).strip()
                
                # Удаляем кавычки если есть
                if (value.startswith("'") and value.endswith("'")) or \
                   (value.startswith('"') and value.endswith('"')):
                    value = value[1:-1]
                
                config_dict[key] = value
                print(f"  📝 {key} = {'*' * min(8, len(value))}...")  # Маскируем для безопасности
    
    except Exception as e:
        print(f"⚠️  Ошибка чтения конфигурации: {e}")
        config_dict = {}
    
    # Значения по умолчанию
    TELEGRAM_TOKEN = config_dict.get('TELEGRAM_TOKEN', '')
    OPENROUTER_API_KEY = config_dict.get('OPENROUTER_API_KEY', '')
    OPENROUTER_DEFAULT_MODEL = config_dict.get('OPENROUTER_DEFAULT_MODEL', 'openai/gpt-4-turbo')
    DEFAULT_MESSAGES_COUNT = int(config_dict.get('DEFAULT_MESSAGES_COUNT', 15))
    MAX_MESSAGES_COUNT = int(config_dict.get('MAX_MESSAGES_COUNT', 50))
    LOG_PATH = config_dict.get('LOG_PATH', 'logs/bot.log')
    ADMIN_CHAT_ID = config_dict.get('ADMIN_CHAT_ID', '')
    NOTIFICATION_LEVEL = config_dict.get('NOTIFICATION_LEVEL', 'ERROR')
    ALLOWED_USERS = config_dict.get('ALLOWED_USERS', '')
    ALLOWED_CHATS = config_dict.get('ALLOWED_CHATS', '')
    
    # Проверяем обязательные поля
    if not TELEGRAM_TOKEN:
        print("❌ ОШИБКА: TELEGRAM_TOKEN не задан в sumBot.conf")
    else:
        print(f"✅ TELEGRAM_TOKEN загружен (длина: {len(TELEGRAM_TOKEN)})")
    
    if not OPENROUTER_API_KEY:
        print("⚠️  ПРЕДУПРЕЖДЕНИЕ: OPENROUTER_API_KEY не задан. AI функции недоступны")
    else:
        print(f"✅ OPENROUTER_API_KEY загружен")
    
    # Преобразование строк в списки
    if ALLOWED_USERS:
        ALLOWED_USERS = [int(user_id.strip()) for user_id in ALLOWED_USERS.split(",") if user_id.strip().isdigit()]
    else:
        ALLOWED_USERS = []
    
    if ALLOWED_CHATS:
        ALLOWED_CHATS = [int(chat_id.strip()) for chat_id in ALLOWED_CHATS.split(",") if chat_id.strip().lstrip('-').isdigit()]
    else:
        ALLOWED_CHATS = []
    
    return {
        'TELEGRAM_TOKEN': TELEGRAM_TOKEN,
        'OPENROUTER_API_KEY': OPENROUTER_API_KEY,
        'OPENROUTER_DEFAULT_MODEL': OPENROUTER_DEFAULT_MODEL,
        'DEFAULT_MESSAGES_COUNT': DEFAULT_MESSAGES_COUNT,
        'MAX_MESSAGES_COUNT': MAX_MESSAGES_COUNT,
        'LOG_PATH': LOG_PATH,
        'ADMIN_CHAT_ID': ADMIN_CHAT_ID,
        'NOTIFICATION_LEVEL': NOTIFICATION_LEVEL,
        'ALLOWED_USERS': ALLOWED_USERS,
        'ALLOWED_CHATS': ALLOWED_CHATS,
    }

# Загружаем конфигурацию при импорте
try:
    print("=" * 50)
    print("Загрузка конфигурации из sumBot.conf...")
    CONFIG = load_config()
    print("✅ Конфигурация загружена успешно!")
    print("=" * 50)
    
    # Telegram Bot API Token
    TELEGRAM_TOKEN = CONFIG['TELEGRAM_TOKEN']
    
    # OpenRouter API Key
    OPENROUTER_API_KEY = CONFIG['OPENROUTER_API_KEY']
    OPENROUTER_DEFAULT_MODEL = CONFIG['OPENROUTER_DEFAULT_MODEL']
    
    # Настройки бота
    DEFAULT_MESSAGES_COUNT = CONFIG['DEFAULT_MESSAGES_COUNT']
    MAX_MESSAGES_COUNT = CONFIG['MAX_MESSAGES_COUNT']
    
    # Настройки логирования
    LOG_PATH = CONFIG['LOG_PATH']
    
    # Настройки уведомлений администратора
    ADMIN_CHAT_ID = CONFIG['ADMIN_CHAT_ID']
    NOTIFICATION_LEVEL = CONFIG['NOTIFICATION_LEVEL']
    
    # Настройки безопасности
    ALLOWED_USERS = CONFIG['ALLOWED_USERS']
    ALLOWED_CHATS = CONFIG['ALLOWED_CHATS']
    
except FileNotFoundError as e:
    print(f"❌ {e}")
    # Значения по умолчанию
    TELEGRAM_TOKEN = ''
    OPENROUTER_API_KEY = ''
    OPENROUTER_DEFAULT_MODEL = 'openai/gpt-4-turbo'
    DEFAULT_MESSAGES_COUNT = 15
    MAX_MESSAGES_COUNT = 50
    LOG_PATH = 'logs/bot.log'
    ADMIN_CHAT_ID = ''
    NOTIFICATION_LEVEL = 'ERROR'
    ALLOWED_USERS = []
    ALLOWED_CHATS = []
except Exception as e:
    print(f"❌ Неизвестная ошибка загрузки конфигурации: {e}")
    # Значения по умолчанию
    TELEGRAM_TOKEN = ''
    OPENROUTER_API_KEY = ''
    OPENROUTER_DEFAULT_MODEL = 'openai/gpt-4-turbo'
    DEFAULT_MESSAGES_COUNT = 15
    MAX_MESSAGES_COUNT = 50
    LOG_PATH = 'logs/bot.log'
    ADMIN_CHAT_ID = ''
    NOTIFICATION_LEVEL = 'ERROR'
    ALLOWED_USERS = []
    ALLOWED_CHATS = []
