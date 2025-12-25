#!/usr/bin/env python
import os
import logging
import traceback

# Создание необходимых директорий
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
        # Запуск бота
        from bot import main
        main()
        
    except KeyboardInterrupt:
        logging.info("Бот остановлен пользователем")
        
    except Exception as e:
        error_message = f"Критическая ошибка при запуске бота: {e}\n\n"
        error_message += traceback.format_exc()
        logging.critical(error_message)
        print(f"Ошибка при запуске: {e}")