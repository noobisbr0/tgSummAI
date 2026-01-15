# test_restoration.py
import asyncio
import logging
import sys
import os

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Добавляем путь к модулям
sys.path.append(os.path.dirname(__file__))


def load_datacleaner():
    """Попытка загрузить DataCleaner"""
    try:
        from data_cleaner import DataCleaner
        return DataCleaner, True
    except ImportError as e:
        logger.error(f"Failed to import DataCleaner: {e}")
        return None, False


def try_build_hyperscan():
    """Try to build hyperscan module"""
    print("\n🔨 Attempting to build hyperscan module...")
    try:
        cpp_dir = os.path.join(os.path.dirname(__file__), "cpp_module")
        if os.path.exists(cpp_dir):
            # Check if build.py exists
            build_script = os.path.join(cpp_dir, "build.py")
            if os.path.exists(build_script):
                import subprocess
                result = subprocess.run(
                    [sys.executable, build_script],
                    cwd=cpp_dir,
                    capture_output=True,
                    text=True
                )
                if result.returncode == 0:
                    print("✅ Hyperscan module built successfully")
                    return True
                else:
                    print(f"❌ Build failed: {result.stderr}")
            else:
                print("❌ build.py not found")
        else:
            print("❌ cpp_module directory not found")
    except Exception as e:
        print(f"❌ Error building module: {e}")
    return False


async def test_restoration_basic():
    """Базовый тест восстановления данных"""

    # Тестовый текст
    example_text = """В городе москва, на улице ленина, 15,
      находится офис компании 'рога и копыта'.
    директором этой организации является иванов иван иванович."""

    print("=" * 60)
    print("БАЗОВЫЙ ТЕСТ ВОССТАНОВЛЕНИЯ ДАННЫХ")
    print("=" * 60)

    # Пробуем загрузить DataCleaner
    DataCleanerClass, datacleaner_available = load_datacleaner()

    if not datacleaner_available:
        print("\n❌ DataCleaner не доступен!")

        # Try to build hyperscan
        if try_build_hyperscan():
            print("\n🔄 Restarting test after build...")
            # Попробуем снова загрузить
            DataCleanerClass, datacleaner_available = load_datacleaner()
            if datacleaner_available:
                print("✅ DataCleaner loaded successfully after build")
            else:
                print("❌ Still cannot import DataCleaner")
                print("\nУстановите необходимые зависимости:")
                print("1. Для NER обработки: pip install transformers torch")
                print("2. Для chunking: pip install semchunk")
                return False
        else:
            print("\nУстановите необходимые зависимости:")
            print("1. Для NER обработки: pip install transformers torch")
            print("2. Для chunking: pip install semchunk")
            return False

    # Инициализация DataCleaner
    try:
        cleaner = DataCleanerClass(chunk_size=300, overlap=20)
        await cleaner.initialize()
    except Exception as e:
        logger.error(f"Ошибка при инициализации DataCleaner: {e}")
        print(f"\n❌ Ошибка при инициализации DataCleaner: {e}")
        return False

    print(f"\nИсходный текст (длина: {len(example_text)}):")
    print(example_text)

    # Очистка текста
    print("\n" + "-" * 60)
    print("ШАГ 1: ОЧИСТКА ТЕКСТА")
    print("-" * 60)

    try:
        result = await cleaner.clean_text(example_text)
    except Exception as e:
        logger.error(f"Ошибка при очистке текста: {e}")
        print(f"\n⚠️ Ошибка при очистке: {e}")

        # Check what features are available
        if hasattr(cleaner, 'features_available'):
            print(f"\nДоступные функции:")
            print(
                f"  Transformers NER: {
                    '✅' if cleaner.features_available.get('transformers')
                    else '❌'}")
            print(
                f"  Hyperscan: {
                    '✅' if cleaner.features_available.get('hyperscan')
                    else '❌'}")

        return False

    print(f"Оригинальный текст: {len(result['original_text'])} символов")
    print(f"Очищенный текст: {len(result['cleaned_text'])} символов")
    print(f"Найдено сущностей: {result['total_entities']}")

    # Показываем очищенный текст
    print(f"\nОчищенный текст:")
    print(result['cleaned_text'])

    # Восстановление текста
    print("\n" + "-" * 60)
    print("ШАГ 2: ВОССТАНОВЛЕНИЕ ТЕКСТА")
    print("-" * 60)

    try:
        restored_text = cleaner.restore_text(
            input(),  # result['cleaned_text'],
            result['mapping'],
            result['ner_groups']
        )
    except Exception as e:
        logger.error(f"Ошибка при восстановлении текста: {e}")
        print(f"\n❌ Ошибка при восстановлении: {e}")
        return False

    print(f"Восстановленный текст: {len(restored_text)} символов")
    print(restored_text)
    # Проверка восстановления
    print("\n" + "-" * 60)
    print("ШАГ 3: ПРОВЕРКА ВОССТАНОВЛЕНИЯ")
    print("-" * 60)

    try:
        verification = cleaner.verify_restoration(
            result['original_text'],
            restored_text,
            result['mapping']
        )
    except Exception as e:
        logger.error(f"Ошибка при проверке восстановления: {e}")
        print(f"\n❌ Ошибка при проверке восстановления: {e}")
        return False

    print(f"Всего сущностей: {verification['total_entities']}")
    print(f"Восстановлено сущностей: {verification['restored_entities']}")
    print(f"Успешность восстановления: {verification['success_rate']:.1%}")

    return verification['perfect_restoration']


async def main():
    """Главная функция тестирования"""
    print("=" * 60)
    print("ТЕСТИРОВАНИЕ ВОССТАНОВЛЕНИЯ ДАННЫХ")
    print("=" * 60)

    try:
        success = await test_restoration_basic()
        if success:
            print("\n✅ ОСНОВНОЙ ТЕСТ ПРОЙДЕН УСПЕШНО!")
        else:
            print("\n⚠️ ОСНОВНОЙ ТЕСТ НЕ ПРОЙДЕН ПОЛНОСТЬЮ")
            print("\nРекомендации:")
            print("1. Установите зависимости: "
                  "pip install transformers torch semchunk")
            print("2. Установите hyperscan: "
                  "sudo apt-get install libhyperscan-dev")
            print("3. Соберите модуль: python cpp_module/build.py")
    except Exception as e:
        print(f"\n❌ ОШИБКА ПРИ ВЫПОЛНЕНИИ ТЕСТА: {e}")


if __name__ == "__main__":
    asyncio.run(main())
