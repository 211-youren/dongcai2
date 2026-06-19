"""
一键环境检查与依赖安装脚本
============================

检查所有必需的Python模块，缺失则自动安装
"""

import sys
import subprocess

# 核心必需模块（必须安装成功）
CORE_PACKAGES = [
    "fastapi",
    "uvicorn", 
    "requests",
    "pandas",
    "numpy",
    "pydantic",
    "python-dotenv",
]

# 重要但可选模块（失败不影响运行）
OPTIONAL_PACKAGES = [
    ("loguru", "日志系统"),
    ("aiohttp", "异步HTTP客户端"),
    ("beautifulsoup4", "HTML解析"),
    ("lxml", "XML/HTML解析器"),
    ("redis", "Redis缓存"),
    ("sqlalchemy", "SQL数据库ORM"),
    ("pydantic-settings", "配置管理"),
    ("python-dateutil", "日期工具"),
    ("tqdm", "进度条显示"),
    ("click", "命令行工具"),
    ("rich", "终端美化输出"),
]


def check_and_install_package(package_name: str, description: str = "", is_core: bool = True) -> bool:
    """检查包是否已安装，未安装则自动安装"""
    
    try:
        __import__(package_name)
        status = "[OK]"
        return True
        
    except ImportError:
        if is_core:
            print(f"  [MISSING] {package_name:<25} - 正在安装...")
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package_name, "-q"],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode == 0:
                try:
                    __import__(package_name)
                    print(f"  [INSTALLED] {package_name:<25} ")
                    return True
                except ImportError:
                    print(f"  [FAILED] {package_name:<25} (import error)")
                    return False
            else:
                print(f"  [FAILED] {package_name:<25} (pip install failed)")
                return False
        else:
            print(f"  [OPTIONAL] {package_name:<25} - 未安装 ({description})")
            return False


def main():
    """主函数：检查所有依赖"""
    
    print("=" * 70)
    print("  东方财富智能投研系统 - 环境检查与依赖安装")
    print("=" * 70)
    
    print("\n[Phase 1] 检查核心必需模块...")
    print("-" * 70)
    
    core_results = []
    for pkg in CORE_PACKAGES:
        success = check_and_install_package(pkg, is_core=True)
        core_results.append(success)
    
    print("\n[Phase 2] 检查重要可选模块...")
    print("-" * 70)
    
    optional_results = []
    for pkg, desc in OPTIONAL_PACKAGES:
        success = check_and_install_package(pkg, description=desc, is_core=False)
        optional_results.append(success)
    
    # 统计结果
    print("\n" + "=" * 70)
    print("  INSTALLATION SUMMARY")
    print("=" * 70)
    
    core_passed = sum(core_results)
    core_total = len(core_results)
    optional_passed = sum(optional_results)
    optional_total = len(optional_results)
    
    print(f"\n  Core Modules:     {core_passed}/{core_total} installed")
    print(f"  Optional Modules: {optional_passed}/{optional_total} installed")
    
    if core_passed == core_total:
        print(f"\n  STATUS: READY TO RUN ")
        print(f"\n  Next Steps:")
        print(f"    1. Start server: python -m uvicorn main:app --port 8000")
        print(f"    2. Open browser: http://localhost:8000/docs")
        print(f"    3. Run tests:   python test_fastapi_backend.py --test-only")
        return 0
    else:
        print(f"\n  STATUS: SOME CRITICAL MODULES MISSING ")
        print(f"\n  Please check the errors above and retry.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
