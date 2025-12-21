# test_hyperscan.py
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from cpp_module import hyperscan_module
    
    # Пример данных для обработки
    words = [
        "12345",
        "test@example.com",
        "+7(123)456-78-90",
        "12.12.2023",
        "3.14",
        "hello.world.test",
        "123-456-789",
        "invalid!!word",
        "10/2024",
        "123/456-789"
    ]

    # Обработка с помощью Hyperscan
    N = len(words)
    results = hyperscan_module.hyperscan_process(N, words)

    # Вывод результатов
    print("✅ Hyperscan test successful!")
    print(f"Входных слов: {N}")
    print("\nРезультаты:")
    for i, (word, result) in enumerate(zip(words, results)):
        print(f"{i+1:2}. '{word}' -> '{result}'")
        
except ImportError as e:
    print(f"❌ Cannot import hyperscan_module: {e}")
    print("\nTry building it first:")
    print("  python build.py")
    
    # Try to build automatically
    print("\nTrying to build automatically...")
    import build
    if build.build_module():
        print("\n✅ Build successful! Try running test again.")
    else:
        print("\n❌ Automatic build failed. Please build manually.")
except Exception as e:
    print(f"❌ Error during test: {e}")