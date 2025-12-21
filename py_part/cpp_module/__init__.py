# cpp_module/__init__.py
import os
import sys
import subprocess
import importlib.util

# Try to import the compiled module
try:
    # First try to import directly (if already compiled)
    from . import hyperscan_module
    HYPERSCAN_AVAILABLE = True
    print("✅ Hyperscan module imported successfully")
except ImportError:
    HYPERSCAN_AVAILABLE = False
    # Module not compiled yet, we'll try to build it
    
def build_module():
    """Build the C++ module if needed"""
    try:
        print("🔨 Building hyperscan module...")
        
        # Get the directory of this file
        module_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Run the build script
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
                
                # Try to import again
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

# Export the module if available
if not HYPERSCAN_AVAILABLE:
    hyperscan_module = build_module()
    HYPERSCAN_AVAILABLE = hyperscan_module is not None

# Export public API
__all__ = ['hyperscan_module', 'HYPERSCAN_AVAILABLE']