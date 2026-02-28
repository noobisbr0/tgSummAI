import os
import sys
import shutil


class ChatDataCleaner:
    """Класс для очистки директории chats_data."""

    @staticmethod
    def cleanup_chats_data():
        """
        Очистка директории chats_data.
        Удаляет все файлы с сообщениями, но оставляет структуру директории.
        """
        chats_data_dir = "chats_data"

        if not os.path.exists(chats_data_dir):
            print(f"❌ Директория {chats_data_dir} не существует")
            return False

        print("=" * 60)
        print("🧹 ОЧИСТКА ИСТОРИИ СООБЩЕНИЙ")
        print("=" * 60)
        print(f"Будет очищена директория: {os.path.abspath(chats_data_dir)}")
        print("=" * 60)

        # Подсчет файлов перед очисткой
        all_files = []
        total_size = 0

        for root, dirs, files in os.walk(chats_data_dir):
            for file in files:
                file_path = os.path.join(root, file)
                all_files.append(file_path)
                total_size += os.path.getsize(file_path)

        print(f"📊 Статистика перед очисткой:")
        print(f"  • Файлов: {len(all_files)}")
        print(f"  • Общий размер: {total_size / 1024:.1f} KB")
        print("=" * 60)

        if not all_files:
            print("✅ Директория уже пуста")
            return True

        # Запрос подтверждения
        response = input(
            "\nВы уверены, что хотите удалить"
            " все сообщения? (да/нет): ").strip().lower()

        if response not in ['да', 'д', 'yes', 'y']:
            print("🚫 Операция отменена")
            return False

        print("\n⏳ Начинаю очистку...")

        # Очищаем содержимое каждого файла
        cleared_count = 0
        error_count = 0

        for file_path in all_files:
            try:
                # Очищаем содержимое файла
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write('')
                cleared_count += 1

                # Показываем прогресс
                if cleared_count % 10 == 0:
                    print((f"  Очищено {cleared_count}/"
                           f"{len(all_files)} файлов..."))

            except Exception as e:
                error_count += 1
                print(f"  ⚠️  Ошибка при очистке {file_path}: {e}")

        print("=" * 60)
        print("📊 РЕЗУЛЬТАТЫ ОЧИСТКИ:")
        print(f"  • Всего файлов: {len(all_files)}")
        print(f"  • Успешно очищено: {cleared_count}")
        print(f"  • Ошибок: {error_count}")

        if error_count == 0:
            print("✅ Директория успешно очищена!")
            return True
        else:
            print(f"⚠️  Очистка завершена с ошибками ({error_count} ошибок)")
            return False

    @staticmethod
    def reset_chats_data():
        """
        Полный сброс директории chats_data (удаление и создание заново)
        ВНИМАНИЕ: Этот метод полностью удаляет директорию!
        """
        chats_data_dir = "chats_data"

        print("=" * 60)
        print("⚠️  ПОЛНЫЙ СБРОС ИСТОРИИ СООБЩЕНИЙ")
        print("=" * 60)
        print(
            f"Директория {chats_data_dir} будет"
            " полностью УДАЛЕНА и создана заново!")
        print("Все данные будут безвозвратно потеряны!")
        print("=" * 60)

        if not os.path.exists(chats_data_dir):
            print("✅ Директория не существует, создаю новую...")
            os.makedirs(chats_data_dir, exist_ok=True)
            return True

        # Подсчет файлов
        file_count = sum([len(files) for _, _, files in os.walk(chats_data_dir)])

        print(f"📊 Будет удалено: {file_count} файлов")
        print("=" * 60)

        # Двойное подтверждение
        response1 = input(
            "\nВы ТОЧНО уверены? Это действие"
            " необратимо! (да/нет): ").strip().lower()
        if response1 not in ['да', 'д', 'yes', 'y']:
            print("🚫 Операция отменена")
            return False

        response2 = input(("Повторите подтверждение "
                           "(напишите 'удалить'): ")).strip()
        if response2 != 'удалить':
            print("🚫 Операция отменена")
            return False

        try:
            # Удаляем директорию полностью
            shutil.rmtree(chats_data_dir)
            print(f"🗑️  Директория {chats_data_dir} удалена")

            # Создаем заново
            os.makedirs(chats_data_dir, exist_ok=True)
            print(f"📁 Директория {chats_data_dir} создана заново")

            print("✅ Полный сброс выполнен успешно!")
            return True

        except Exception as e:
            print(f"❌ Ошибка при сбросе директории: {e}")
            return False


if __name__ == "__main__":
    print("=" * 60)
    print("🧹 СКРИПТ ОЧИСТКИ HISTORY")
    print("=" * 60)
    print("Выберите действие:")
    print("1. Очистить содержимое файлов (безопасно)")
    print("2. Полный сброс директории (опасно!)")
    print("3. Показать статистику")
    print("4. Выход")
    print("=" * 60)

    try:
        choice = input("\nВаш выбор (1-4): ").strip()

        if choice == "1":
            ChatDataCleaner.cleanup_chats_data()
        elif choice == "2":
            ChatDataCleaner.reset_chats_data()
        elif choice == "3":
            # Показать статистику
            chats_data_dir = "chats_data"

            if os.path.exists(chats_data_dir):
                all_files = []
                total_size = 0

                for root, dirs, files in os.walk(chats_data_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        all_files.append(file_path)
                        total_size += os.path.getsize(file_path)

                print("\n📊 СТАТИСТИКА:")
                print(f"Директория: {os.path.abspath(chats_data_dir)}")
                print(f"Всего файлов: {len(all_files)}")
                print(f"Общий размер: {total_size / 1024:.1f} KB")

                if all_files:
                    print("\n📋 Примеры файлов (первые 10):")
                    for i, file_path in enumerate(all_files[:10], 1):
                        file_name = os.path.basename(file_path)
                        file_size = os.path.getsize(file_path)
                        print(f"  {i:2d}. {file_name} - {file_size} байт")
            else:
                print(f"❌ Директория {chats_data_dir} не существует")
        elif choice == "4":
            print("👋 Выход")
        else:
            print("❌ Неверный выбор")

    except KeyboardInterrupt:
        print("\n\n🚫 Операция прервана пользователем")
    except Exception as e:
        print(f"❌ Ошибка: {e}")
