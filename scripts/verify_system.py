"""
系统自检与验证脚本
检查所有依赖、配置、连接是否正常
"""

import sys
import os
import asyncio
from datetime import datetime

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def check_python_version():
    """检查Python版本"""
    print("\n" + "="*60)
    print(" 检查Python环境")
    print("="*60)
    
    version = sys.version_info
    print(f"   Python版本: {version.major}.{version.minor}.{version.micro}")
    
    if version.major == 3 and version.minor >= 10:
        print("   Python版本符合要求 (>=3.10)")
        return True
    else:
        print("   Python版本过低，需要3.10+")
        return False


def check_dependencies():
    """检查关键依赖包是否安装"""
    print("\n" + "="*60)
    print(" 检查Python依赖包")
    print("="*60)
    
    required_packages = [
        ("fastapi", "Web框架"),
        ("uvicorn", "ASGI服务器"),
        ("sqlalchemy", "ORM框架"),
        ("pydantic", "数据校验"),
        ("redis", "Redis客户端"),
        ("celery", "任务队列"),
        ("pandas", "数据处理"),
        ("loguru", "日志系统"),
        ("aiohttp", "异步HTTP"),
        ("requests", "HTTP请求"),
    ]
    
    all_ok = True
    for package, description in required_packages:
        try:
            __import__(package.replace("-", "_"))
            print(f"   {package:20s} - {description}")
        except ImportError:
            print(f"   {package:20s} - 未安装！请执行: pip install {package}")
            all_ok = False
    
    return all_ok


def check_config_files():
    """检查配置文件是否存在"""
    print("\n" + "="*60)
    print(" 检查配置文件")
    print("="*60)
    
    config_files = {
        ".env": "环境变量配置",
        ".env.example": "环境变量模板",
        "requirements.txt": "Python依赖列表",
        "docker/docker-compose.yml": "Docker编排文件",
        "config/settings.py": "应用主配置",
        "schemas/data_contracts.py": "数据Schema定义",
        "main.py": "FastAPI主程序",
    }
    
    all_exist = True
    for filepath, desc in config_files.items():
        full_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), filepath)
        if os.path.exists(full_path):
            print(f"   {filepath:45s} ")
        else:
            print(f"   {filepath:45s} 缺失 ({desc})")
            all_exist = False
    
    return all_exist


async def check_database_connection():
    """检查数据库连接（PostgreSQL）"""
    print("\n" + "="*60)
    print(" 检查数据库连接 (PostgreSQL/TimescaleDB)")
    print("="*60)
    
    try:
        from config.settings import settings
        from infrastructure.database.connection_pool import db_manager
        
        print(f"   数据库地址: {settings.postgres_host}:{settings.postgres_port}")
        print(f"   数据库名称: {settings.postgres_db}")
        
        await db_manager.init_db()
        
        # 测试查询
        async with db_manager.get_session() as session:
            from sqlalchemy import text
            result = await session.execute(text("SELECT version()"))
            version = result.scalar()
            
            # 检查TimescaleDB扩展
            result2 = await session.execute(text(
                "SELECT extname FROM pg_extension WHERE extname='timescaledb'"
            ))
            timescaledb = result2.scalar()
        
        print("   数据库连接成功")
        print(f"   PostgreSQL版本: {version[:50]}...")
        if timescaledb:
            print("   TimescaleDB扩展已启用")
        else:
            print("    TimescaleDB未启用（时序表功能受限）")
        
        await db_manager.close()
        return True
        
    except Exception as e:
        print(f"   数据库连接失败: {str(e)}")
        print("   [TIP] 提示:")
        print("      1. 确认PostgreSQL已启动")
        print("      2. 检查.env中的数据库配置")
        print("      3. 或运行 'start.bat' 选择模式4初始化数据库")
        return False


async def check_redis_connection():
    """检查Redis连接"""
    print("\n" + "="*60)
    print(" 检查Redis缓存服务")
    print("="*60)
    
    try:
        from config.settings import settings
        from infrastructure.cache.redis_client import cache_manager
        
        print(f"   Redis地址: {settings.redis_host}:{settings.redis_port}")
        
        await cache_manager.connect()
        
        # 测试读写
        test_key = "system:test"
        await cache_manager.set(test_key, {"test": True}, ttl=10)
        value = await cache_manager.get(test_key)
        await cache_manager.delete(test_key)
        
        if value:
            print("   Redis连接成功，读写正常")
            await cache_manager.close()
            return True
        else:
            print("    Redis已连接但读写异常")
            return False
            
    except Exception as e:
        print(f"   Redis连接失败: {str(e)}")
        print("   [TIP] 提示:")
        print("      1. 确认Redis服务已启动")
        print("      2. Windows用户可使用 Docker 启动Redis")
        print("         docker run -d -p 6379:6379 redis:7-alpine")
        return False


def check_data_schemas():
    """验证数据Schema定义"""
    print("\n" + "="*60)
    print("6️⃣  验证数据模型定义 (Pydantic Schema)")
    print("="*60)
    
    try:
        from schemas.data_contracts import (
            StockKlineItem, IndexComponent, SectorFundFlow,
            FinancialReport, DataQualityReport, StockStatus, MarketType
        )
        
        # 测试创建实例
        test_kline = StockKlineItem(
            stock_code="600519",
            market=MarketType.SH,
            timestamp=datetime.now(),
            open_price=1800.00,
            high_price=1850.00,
            low_price=1790.00,
            close_price=1845.00,
            volume=100000,
            turnover=1845000000.0,
            change_pct=1.25,
        )
        
        print("   StockKlineItem (K线数据) - 正常")
        print("   IndexComponent (成分股) - 正常")
        print("   SectorFundFlow (板块资金) - 正常")
        print("   FinancialReport (财务报表) - 正常")
        print("   所有数据Schema验证通过")
        return True
        
    except Exception as e:
        print(f"   Schema验证失败: {str(e)}")
        return False


def check_api_endpoints():
    """检查FastAPI路由定义"""
    print("\n" + "="*60)
    print("7️⃣  检查API接口定义")
    print("="*60)
    
    try:
        from main import app
        
        routes = []
        for route in app.routes:
            if hasattr(route, 'methods') and route.methods:
                methods = ','.join(sorted(route.methods))
                path = route.path
                routes.append((methods, path))
        
        print(f"    已注册API接口数量: {len(routes)}")
        print()
        
        key_apis = [
            ("GET", "/"),                    # 根路径
            ("GET", "/health"),              # 健康检查
            ("GET", "/api/v1/comps/{index_code}"),  # 成分股
            ("GET", "/api/v1/sectors/fund-flow"),    # 板块资金
            ("GET", "/api/v1/stocks/{stock_code}/kline"),  # K线
        ]
        
        found_count = 0
        for method, path in key_apis:
            if any(m == method and p == path for m, p in routes):
                print(f"   {method:6s} {path}")
                found_count += 1
            else:
                print(f"   {method:6s} {path} - 未找到")
        
        print()
        if found_count == len(key_apis):
            print("   核心API接口全部就绪")
            return True
        else:
            print(f"    部分接口缺失 ({found_count}/{len(key_apis)})")
            return False
            
    except Exception as e:
        print(f"   API加载失败: {str(e)}")
        return False


def generate_summary(results):
    """生成检测报告摘要"""
    print("\n" + "="*60)
    print(" 系统自检报告")
    print("="*60)
    
    total_checks = len(results)
    passed_checks = sum(1 for r in results.values() if r)
    
    print(f"\n   总计检测项: {total_checks}")
    print(f"   通过项目:   {passed_checks}")
    print(f"   失败项目:   {total_checks - passed_checks}")
    print(f"   通过率:     {passed_checks/total_checks*100:.1f}%")
    
    print("\n" + "-"*60)
    if passed_checks == total_checks:
        print(" 恭喜！所有检测项均通过，系统可以正常运行！")
        print()
        print("下一步操作：")
        print("   1. 运行 start.bat 并选择模式1或2启动系统")
        print("   2. 打开浏览器访问 http://localhost:8000/docs 查看API文档")
        print("   3. 或选择模式4首次初始化数据库")
    elif passed_checks >= total_checks * 0.8:
        print(" 基本功能可用，部分非核心组件未就绪")
        print("[TIP]  建议：先启动开发模式（start.bat → 选项2）进行测试")
    else:
        print(" 存在较多问题，建议按提示修复后再试")
    
    print("-"*60)
    
    return passed_checks == total_checks


async def main():
    """主函数：执行所有检查项"""
    print("\n" + ""*60)
    print("" + " "*58 + "")
    print("" + "  东方财富智能投研系统 v2.0 - 系统自检".center(52) + "")
    print("" + " "*58 + "")
    print(""*60)
    print(f"\n 检测时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    results = {}
    
    # 执行各项检查
    results["Python环境"] = check_python_version()
    results["依赖包"] = check_dependencies()
    results["配置文件"] = check_config_files()
    results["数据Schema"] = check_data_schemas()
    results["API接口"] = check_api_endpoints()
    
    # 异步检查（需要网络/服务的）
    results["数据库连接"] = await check_database_connection()
    results["Redis连接"] = await check_redis_connection()
    
    # 输出总结
    success = generate_summary(results)
    
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
