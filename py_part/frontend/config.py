import os
from dotenv import load_dotenv

# Загрузка переменных окружения из .env файла
load_dotenv()

# Telegram Bot API Token
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")

# OpenRouter API Key
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_DEFAULT_MODEL = os.getenv("OPENROUTER_DEFAULT_MODEL", "openai/gpt-4-turbo")

# Настройки бота
DEFAULT_MESSAGES_COUNT = 15  # Количество сообщений для суммаризации по умолчанию
MAX_MESSAGES_COUNT = 50      # Максимальное количество сообщений для суммаризации

# Настройки логирования
LOG_PATH = "logs/bot.log"

# Настройки уведомлений администратора через Telegram
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")  # ID чата администратора в Telegram
NOTIFICATION_LEVEL = os.getenv("NOTIFICATION_LEVEL", "ERROR")  # ERROR, WARNING, INFO

# Настройки безопасности (опционально)
ALLOWED_USERS = os.getenv("ALLOWED_USERS", "")
ALLOWED_CHATS = os.getenv("ALLOWED_CHATS", "")

# Преобразование строк в списки, если указаны
if ALLOWED_USERS:
    ALLOWED_USERS = [int(user_id.strip()) for user_id in ALLOWED_USERS.split(",") if user_id.strip().isdigit()]
else:
    ALLOWED_USERS = []

if ALLOWED_CHATS:
    ALLOWED_CHATS = [int(chat_id.strip()) for chat_id in ALLOWED_CHATS.split(",") if chat_id.strip().lstrip('-').isdigit()]
else:
    ALLOWED_CHATS = []