import os
import logging
import traceback
import sys
import shutil

# Добавляем путь к модулям
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))


def clean_chats_data_directory():
    """
    Очистка директории chats_data перед запуском бота.
    Удаляет все содержимое файлов, но оставляет структуру директории.
    """
    chats_data_dir = "chats_data"
    absolute_path = os.path.abspath(chats_data_dir)

    if not os.path.exists(absolute_path):
        print(
            f"⚠️  Директория {absolute_path} не "
            "существует. Будет создана автоматически.")
        return True

    try:
        # Проверяем, что это действительно наша директория (дополнительная
        # безопасность)
        if not os.path.isdir(absolute_path):
            print(f"❌ {absolute_path} не является директорией")
            return False

        # Получаем список всех файлов
        all_files = []
        for root, dirs, files in os.walk(absolute_path):
            for file in files:
                file_path = os.path.join(root, file)
                all_files.append(file_path)

        if not all_files:
            print(f"✅ Директория {absolute_path} уже пуста")
            return True

        print(
            f"🧹 Найдено {
                len(all_files)} файлов для очистки в {absolute_path}")

        # Счетчики для статистики
        cleared_count = 0
        error_count = 0

        # Очищаем содержимое каждого файла
        for file_path in all_files:
            try:
                # Открываем файл в режиме записи (очищает содержимое)
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write('')  # Записываем пустую строку
                cleared_count += 1

                # Логируем каждый очищенный файл
                if cleared_count <= 10:  # Показываем первые 10 файлов
                    file_name = os.path.basename(file_path)
                    print(f"  ↳ Очищен: {file_name}")

            except Exception as e:
                error_count += 1
                print(f"  ⚠️  Ошибка при очистке {file_path}: {e}")
                # Продолжаем очистку других файлов

        # Удаляем пустые поддиректории
        for root, dirs, files in os.walk(absolute_path, topdown=False):
            for dir_name in dirs:
                dir_path = os.path.join(root, dir_name)
                try:
                    # Проверяем, пустая ли директория
                    if not os.listdir(dir_path):
                        os.rmdir(dir_path)
                        print(f"  ↳ Удалена пустая директория: {dir_path}")
                except Exception as e:
                    print(
                        f"  ⚠️  Ошибка при удалении директории {dir_path}:"
                        f" {e}")

        # Статистика
        print(f"\n📊 Статистика очистки:")
        print(f"  • Всего файлов: {len(all_files)}")
        print(f"  • Успешно очищено: {cleared_count}")
        print(f"  • Ошибок: {error_count}")

        if error_count == 0:
            print(f"✅ Директория {absolute_path} успешно очищена!")
        else:
            print(
                f"⚠️  Директория {absolute_path} "
                f"очищена с ошибками ({error_count} ошибок)")

        return True

    except Exception as e:
        print(
            "❌ Критическая ошибка при "
            f"очистке директории {absolute_path}: {e}")
        traceback.print_exc()
        return False


def ask_confirmation():
    """
    Запрашивает подтверждение у пользователя перед очисткой
    """
    print("\n" + "=" * 60)
    print("⚠️  ВНИМАНИЕ: ОЧИСТКА ИСТОРИИ СООБЩЕНИЙ")
    print("=" * 60)
    print("Эта операция удалит ВСЕ сохраненные сообщения из всех чатов.")
    print("Данные будут полностью удалены и не подлежат восстановлению!")
    print("=" * 60)

    while True:
        response = input(
            "\nВы уверены, что хотите"
            " очистить историю сообщений? (да/нет): ").strip().lower()

        if response in ['да', 'д', 'yes', 'y']:
            return True
        elif response in ['нет', 'н', 'no', 'n']:
            return False
        else:
            print("Пожалуйста, введите 'да' или 'нет'")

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


def create_directories():
    """Создание необходимых директорий для работы бота"""
    directories = [
        "chats_data",  # Новая директория для сообщений
        "data",
        "logs"
    ]

    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        print(f"✅ Создана/проверена директория: {directory}")


if __name__ == "__main__":
    try:
        print("=" * 60)
        print("🚀 ЗАПУСК AI SUMMARY BOT")
        print("=" * 60)
        print("----- для очистки директорий"
              " с сообщениями используйте флаг --clean -----")
        # Параметр для автоматической очистки
        if len(sys.argv) > 1 and sys.argv[1] == "--clean":
            print("\n🔧 Режим очистки включен")
            if ask_confirmation():
                if clean_chats_data_directory():
                    print("\n✅ Очистка завершена. Запускаю бота...")
                else:
                    print("\n❌ Очистка не удалась. Выход.")
                    sys.exit(1)
            else:
                print("\n🚫 Очистка отменена пользователем.")
                print("Запускаю бота без очистки...")
        else:
            print("\n📁 Проверка директорий...")

        # Создаем необходимые директории
        create_directories()

        # Проверяем конфигурацию перед запуском
        if not check_config():
            sys.exit(1)

        # Показываем справку по параметрам
        if len(sys.argv) > 1 and sys.argv[1] in ["--help", "-h"]:
            print("\n📖 Использование:")
            print("  python run.py       "
                  "             - Запуск бота без очистки")
            print("  python run.py --clean        "
                  "   - Очистка истории и запуск бота")
            print("  python run.py --help или -h     - Показать эту справку")
            print("\n⚙️  Дополнительные команды:")
            print("  /clear_history confirm        "
                  "  - Очистить историю текущего чата")
            print("  /stats                    "
                  "      - Показать статистику сообщений")
            print("\n💾 Сообщения сохраняются в: chats_data/")
            sys.exit(0)

        # Настройка базового логирования для отслеживания ошибок запуска
        logging.basicConfig(
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            level=logging.INFO,
            filename="logs/startup.log"
        )

        # Запуск бота
        print("\n🤖 Запуск AI Summary Bot...")
        from bot import main
        main()

    except KeyboardInterrupt:
        logging.info("Бот остановлен пользователем")
        print("\n\n🛑 Бот остановлен пользователем")

    except Exception as e:
        error_message = f"Критическая ошибка при запуске бота: {e}\n\n"
        error_message += traceback.format_exc()
        logging.critical(error_message)
        print(f"\n❌ Ошибка при запуске: {e}")
        print("\nДля подробной информации смотрите logs/startup.log")
