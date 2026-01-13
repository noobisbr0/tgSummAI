#!/usr/bin/env python
import os
import logging
import traceback
import sys

# Добавляем путь к модулям
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Проверка конфигурации перед запуском
def check_config():
    """Проверка наличия файла конфигурации"""
    config_paths = [
        "sumBot.conf",
        os.path.join("py_part", "frontend", "sumBot.conf"),
        os.path.join(os.path.dirname(__file__), "sumBot.conf"),
    ]
    
    for path in config_paths:
        if os.path.exists(path):
            print(f"✅ Найден файл конфигурации: {path}")
            return True
    
    print("❌ Файл конфигурации sumBot.conf не найден!")
    print("\nСоздайте файл sumBot.conf с содержимым:")
    print("""
TELEGRAM_TOKEN=ваш_токен_телеграм_бота
OPENROUTER_API_KEY=ваш_ключ_api_openrouter
OPENROUTER_DEFAULT_MODEL=openai/gpt-4-turbo
DEFAULT_MESSAGES_COUNT=15
MAX_MESSAGES_COUNT=50
LOG_PATH=logs/bot.log
ADMIN_CHAT_ID=123456789
NOTIFICATION_LEVEL=ERROR
""")
    return False

# Создание необходимых директорий
os.makedirs("chats_data", exist_ok=True)  # Новая директория для сообщений
os.makedirs("data", exist_ok=True)
os.makedirs("logs", exist_ok=True)

# Настройка базового логирования для отслеживания ошибок запуска
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename="logs/startup.log"
)

if __name__ == "__main__":
    try:
        # Проверяем конфигурацию перед запуском
        if not check_config():
            sys.exit(1)
        
        # Запуск бота
        from bot import main
        main()
        
    except KeyboardInterrupt:
        logging.info("Бот остановлен пользователем")
        print("\n\nБот остановлен пользователем")
        
    except Exception as e:
        error_message = f"Критическая ошибка при запуске бота: {e}\n\n"
        error_message += traceback.format_exc()
        logging.critical(error_message)
        print(f"❌ Ошибка при запуске: {e}")
