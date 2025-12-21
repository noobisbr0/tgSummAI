# build.py
import os
import sys
import subprocess
import shutil

def build_module():
    """Build the C++ module"""
    print("🔨 Building hyperscan module...")
    
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Check for required files
    if not os.path.exists(os.path.join(current_dir, "hyperscan_module.cpp")):
        print("❌ hyperscan_module.cpp not found")
        return False
    
    # Create build directory
    build_dir = os.path.join(current_dir, "build")
    if os.path.exists(build_dir):
        shutil.rmtree(build_dir)
    os.makedirs(build_dir)
    
    try:
        # Run setup.py to build the module
        result = subprocess.run(
            [sys.executable, "setup.py", "build_ext", "--inplace"],
            cwd=current_dir,
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            print("✅ Module built successfully!")
            
            # Find the compiled module
            for file in os.listdir(current_dir):
                if file.startswith("hyperscan_module") and file.endswith(".so"):
                    print(f"✅ Found compiled module: {file}")
                    return True
        else:
            print(f"❌ Build failed with error:")
            print(result.stderr)
            return False
            
    except Exception as e:
        print(f"❌ Error during build: {e}")
        return False
    
    print("❌ No compiled module found after build")
    return False

def main():
    """Main build function"""
    if build_module():
        print("\n✅ Build completed successfully!")
        print("\nYou can now import the module with:")
        print("  from cpp_module import hyperscan_module")
        return 0
    else:
        print("\n❌ Build failed!")
        print("\nMake sure you have:")
        print("1. Hyperscan installed (sudo apt-get install libhyperscan-dev)")
        print("2. Python development headers (sudo apt-get install python3-dev)")
        print("3. C++ compiler (sudo apt-get install g++)")
        return 1

if __name__ == "__main__":
    sys.exit(main())