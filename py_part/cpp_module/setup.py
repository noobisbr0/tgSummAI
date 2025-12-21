# setup.py
from setuptools import setup, Extension
import pybind11
import os
import sys
import subprocess

# Check if hyperscan is installed
def check_hyperscan():
    """Check if hyperscan is available on the system"""
    try:
        # Try to compile a simple test program
        test_code = """
        #include <hs/hs.h>
        int main() { return 0; }
        """
        
        with open('test_hs.c', 'w') as f:
            f.write(test_code)
        
        result = subprocess.run(
            ['gcc', '-o', 'test_hs', 'test_hs.c', '-lhs'],
            capture_output=True
        )
        
        # Clean up
        for f in ['test_hs.c', 'test_hs']:
            if os.path.exists(f):
                os.remove(f)
        
        return result.returncode == 0
    except:
        return False

# Try to find hyperscan headers and libraries
def find_hyperscan():
    """Find hyperscan installation"""
    possible_paths = [
        '/usr/include',
        '/usr/local/include',
        '/usr/include/hs',
        '/usr/local/include/hs',
        '/opt/homebrew/include',  # macOS
    ]
    
    for path in possible_paths:
        hs_h_path = os.path.join(path, 'hs', 'hs.h')
        if os.path.exists(hs_h_path):
            return path
    
    return None

# Check for hyperscan
if not check_hyperscan():
    print("⚠️  Hyperscan not found. Please install hyperscan first:")
    print("  Ubuntu/Debian: sudo apt-get install libhyperscan-dev")
    print("  macOS: brew install hyperscan")
    print("  Or build from source: https://github.com/intel/hyperscan")
    sys.exit(1)

# Find hyperscan headers
hs_include = find_hyperscan()
if not hs_include:
    print("❌ Could not find hyperscan headers")
    sys.exit(1)

print(f"✅ Found hyperscan at: {hs_include}")

ext_modules = [
    Extension(
        'hyperscan_module',
        ['hyperscan_module.cpp'],
        include_dirs=[
            pybind11.get_include(),
            pybind11.get_include(user=True),
            hs_include
        ],
        libraries=['hs'],
        language='c++',
        extra_compile_args=[
            '-std=c++17',
            '-O3',
            '-fPIC',
            '-Wall',
            '-Wextra',
        ],
    ),
]

setup(
    name='hyperscan-module',
    version='1.0.0',
    ext_modules=ext_modules,
    install_requires=['pybind11>=2.10.0'],
    python_requires='>=3.7',
)