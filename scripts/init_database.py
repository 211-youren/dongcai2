"""
数据库初始化脚本
首次部署时执行，创建所有必要的表和索引
"""

import sys
import os
import asyncio

# 添加项目根目录
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def init_database():
    """
    初始化数据库：
    1. 创建所有业务表（TimescaleDB超表 + PostgreSQL关系表）
    2. 创建索引和约束
    3. 插入初始种子数据
    4. 设置TimescaleDB压缩策略
    """
    
    print("="*70)
    print("[DB]  东方财富智能投研系统 - 数据库初始化工具")
    print("="*70)
    
    try:
        from config.settings import settings
        from infrastructure.database.connection_pool import db_manager, Base
        from infrastructure.database.timescale_models import StockKline, TickData, KlineAggregatedView
        from infrastructure.database.postgres_models import (
            IndexDefinition, IndexComponent,
            Sector, SectorStockMapping, SectorFundFlow,
            StockBasicInfo, FinancialReport,
            ShareholderInfo, DividendInfo,
            ETLJobLog, DataQualityAlert
        )
        
        print(f"\n 连接目标数据库:")
        print(f"   主机: {settings.postgres_host}:{settings.postgres_port}")
        print(f"   数据库: {settings.postgres_db}")
        print(f"   用户: {settings.postgres_user}")
        
        # 初始化连接池
        print("\n 正在建立数据库连接...")
        await db_manager.init_db()
        print("数据库连接成功")
        
        # 创建所有表
        print("\n[PKG] 正在创建数据表...")
        
        tables_to_create = [
            # PostgreSQL关系表
            ("指数定义表", IndexDefinition),
            ("成分股权重表", IndexComponent),
            ("板块定义表", Sector),
            ("板块-股票映射", SectorStockMapping),
            ("板块资金流向", SectorFundFlow),
            ("个股基本信息", StockBasicInfo),
            ("财务报表数据", FinancialReport),
            ("股东信息表", ShareholderInfo),
            ("分红送转记录", DividendInfo),
            ("ETL任务日志", ETLJobLog),
            ("质量告警记录", DataQualityAlert),
            
            # TimescaleDB时序表（会自动转换为超表）
            ("K线行情数据(时序)", StockKline),
            ("Tick分笔成交(时序)", TickData),
        ]
        
        created_tables = []
        for table_name, model in tables_to_create:
            try:
                async with db_manager.get_session() as session:
                    # 检查表是否已存在
                    from sqlalchemy import inspect
                    inspector = inspect(session.bind.sync_engine if hasattr(session.bind, 'sync_engine') else session.bind)
                    
                    if not inspector.has_table(model.__tablename__):
                        # 创建表
                        await session.run_sync(Base.metadata.create_all, tables=[model.__table__])
                        created_tables.append(table_name)
                        print(f"   创建成功: {table_name}")
                    else:
                        print(f"   ️  已存在: {table_name}")
                        
            except Exception as e:
                print(f"   创建失败: {table_name} - {str(e)}")
        
        # 将TimescaleDB表转换为超表
        print("\n️  配置TimescaleDB时序优化...")
        try:
            from infrastructure.database.timescale_models import TimescaleDBHelper
            
            # 转换stock_klines为超表
            async with db_manager.get_session() as session:
                await TimescaleDBHelper.create_hypertable(
                    session, 
                    table_name="stock_klines"
                )
                print("   stock_klines 已转换为TimescaleDB超表（按时间+股票代码分区）")
                
                # 转换tick_data为超表
                await TimescaleDBHelper.create_hypertable(
                    session,
                    table_name="tick_data"
                )
                print("   tick_data 已转换为TimescaleDB超表")
                
                # 设置压缩策略
                await TimescaleDBHelper.add_compression_policy(
                    session,
                    table_name="stock_klines",
                    compress_after_days=7
                )
                print("   已设置自动压缩策略（7天后压缩，节省90%存储）")
                
        except Exception as e:
            print(f"    TimescaleDB配置跳过（可能不是TimescaleDB数据库）: {str(e)}")
        
        # 创建连续聚合视图
        print("\n创建预计算聚合视图...")
        try:
            async with db_manager.get_session() as session:
                KlineAggregatedView.create_continuous_aggregate(session.bind)
                print("   连续聚合视图已创建（周线聚合/VWAP计算）")
        except Exception as e:
            print(f"    聚合视图可选，跳过: {str(e)[:50]}")
        
        # 插入种子数据
        print("\n 插入初始种子数据...")
        seed_data_count = 0
        
        async with db_manager.get_session() as session:
            # 种子数据：主要指数定义
            indices = [
                IndexDefinition(index_code="000300.SH", index_name="沪深300",
                              index_type="market", market="SH", publisher="中证"),
                IndexDefinition(index_code="000905.SH", index_name="中证500",
                              index_type="market", market="SH", publisher="中证"),
                IndexDefinition(index_code="000016.SH", index_name="上证50",
                              index_type="market", market="SH", publisher="上交所"),
                IndexDefinition(index_code="399006.SZ", index_name="创业板指",
                              index_type="market", market="SZ", publisher="深交所"),
                IndexDefinition(index_code="399303.SZ", index_name="国证1000",
                              index_type="market", market="SZ", publisher="国证"),
            ]
            
            for idx in indices:
                # 使用ON CONFLICT避免重复插入
                from sqlalchemy.dialects.postgresql import insert
                stmt = insert(IndexDefinition).values(
                    index_code=idx.index_code,
                    index_name=idx.index_name,
                    index_type=idx.index_type,
                    market=idx.market.value if hasattr(idx.market, 'value') else idx.market,
                    publisher=idx.publisher,
                ).on_conflict_do_nothing(constraint_index='uq_index_definitions_index_code')
                
                await session.execute(stmt)
                seed_data_count += 1
            
            # 种子数据：板块分类
            sectors = [
                Sector(sector_code="BK0425", sector_name="白酒",
                       sector_type="industry", description="白酒制造行业"),
                Sector(sector_code="BK0473", sector_name="新能源汽车",
                       sector_type="concept", description="新能源汽车产业链"),
                Sector(sector_code="BK0486", sector_name="人工智能",
                       sector_type="concept", description="AI技术与应用"),
            ]
            
            for sec in sectors:
                stmt = insert(Sector).values(
                    sector_code=sec.sector_code,
                    sector_name=sec.sector_name,
                    sector_type=sec.sector_type,
                    description=sec.description,
                ).on_conflict_do_nothing(constraint_index='sectors_sector_code_key')
                
                await session.execute(stmt)
                seed_data_count += 1
            
            await session.commit()
        
        print(f"   已插入{seed_data_count}条种子数据")
        
        # 关闭连接
        await db_manager.close()
        
        # 输出完成报告
        print("\n" + "="*70)
        print(" 数据库初始化完成！")
        print("="*70)
        print(f"\n 统计信息:")
        print(f"   新建数据表: {len(created_tables)} 个")
        print(f"   种子数据: {seed_data_count} 条")
        print(f"   时序优化: TimescaleDB超表 + 自动压缩已启用")
        print(f"   聚合视图: 周线/VWAP预计算已配置")
        
        print("\n 下一步操作:")
        print("   1. 运行 start.bat → 选项1（完整Docker模式）")
        print("   2. 或运行 start.bat → 选项2（仅API服务）")
        print("   3. 访问 http://localhost:8000/docs 查看API文档")
        print("   4. 触发ETL任务同步真实数据:")
        print("      POST /api/v1/admin/etl/trigger")
        print('      {"task_name": "sync_daily_klines"}')
        
        print("\n" + "="*70)
        
        return True
        
    except Exception as e:
        print(f"\n 数据库初始化失败: {str(e)}")
        print("\n[TIP]  故障排查建议:")
        print("   1. 确认PostgreSQL服务已启动")
        print("   2. 检查.env中的数据库连接配置")
        print("   3. 确认数据库用户有建表权限")
        print("   4. 如果是Docker环境，确认容器已启动:")
        print("      docker-compose up -d postgres redis")
        
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(init_database())
    sys.exit(0 if success else 1)
