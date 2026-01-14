import os
import sys
import subprocess
import importlib.util

# Пробуем импортировать скомпилированный модуль
try:
    # Сначала попробуем импортировать напрямую (если он уже скомпилирован)
    from . import hyperscan_module
    HYPERSCAN_AVAILABLE = True
    print("✅ Hyperscan module imported successfully")
except ImportError:
    HYPERSCAN_AVAILABLE = False
    # Придется компилировать
    
def build_module():
    """Компилируем модуль по необходимости"""
    try:
        print("🔨 Building hyperscan module...")
        
        module_dir = os.path.dirname(os.path.abspath(__file__))
        
        build_script = os.path.join(module_dir, "build.py")
        if os.path.exists(build_script):
            result = subprocess.run(
                [sys.executable, build_script],
                cwd=module_dir,
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                print("✅ Module built successfully")
                
                # Пытаемся импортировать заново
                spec = importlib.util.spec_from_file_location(
                    "hyperscan_module", 
                    os.path.join(module_dir, "hyperscan_module.py")
                )
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[spec.name] = module
                    spec.loader.exec_module(module)
                    return module
            else:
                print(f"❌ Build failed: {result.stderr}")
        else:
            print("❌ build.py not found")
    except Exception as e:
        print(f"❌ Error building module: {e}")
    
    return None

# Экспортируем модуль по возможности
if not HYPERSCAN_AVAILABLE:
    hyperscan_module = build_module()
    HYPERSCAN_AVAILABLE = hyperscan_module is not None

# Экспорт API
__all__ = ['hyperscan_module', 'HYPERSCAN_AVAILABLE']