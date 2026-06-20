"""
Apache Airflow DAG - 东方财富数据同步工作流
实现盘中实时更新 + 盘后批量处理的完整调度策略

DAG列表：
1. daily_market_data_sync: 每日盘后全量数据同步（15:35执行）
2. realtime_intraday_update: 盘中实时数据更新（每5分钟）
3. quarterly_fundamental_sync: 季度财报数据同步
4. data_quality_check: 数据质量检测与告警

使用方式：
    airflow dags trigger daily_market_data_sync
    airflow dags trigger realtime_intraday_update
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.providers.redis.hooks.redis import RedisHook
from airflow.utils.dates import days_ago

from loguru import logger


# ============================================
# 默认参数配置
# ============================================
default_args = {
    'owner': 'dongfangcaifu_quant',
    'depends_on_past': False,
    'email': ['admin@example.com'],
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 3,
    'retry_delay': timedelta(minutes=5),
    'catchup': False,  # 不补跑历史任务
}


# ============================================
# DAG 1: 每日盘后数据同步（核心流程）
# ============================================
with DAG(
    dag_id='daily_market_data_sync',
    default_args=default_args,
    description='每日15:35盘后自动同步K线、成分股、资金流向等数据',
    schedule_interval='30 15 * * 1-5',  # 周一至周五 15:30执行
    start_date=days_ago(1),
    dagrun_timeout=timedelta(hours=2),
    max_active_runs=1,
    tags=['market-data', 'post-market', 'critical'],
) as dag_daily:
    
    # Task 1: 同步全市场日K线数据
    def sync_daily_klines(**context):
        """同步当日所有A股的日K线数据到TimescaleDB"""
        from etl.tasks.celery_app import collect_daily_kline_batch
        from collectors.market_data_collector import MarketDataCollector
        
        collector = MarketDataCollector()
        
        # 获取全市场股票代码列表
        stock_list = collector.get_all_stock_codes()
        logger.info(f"开始同步{len(stock_list)}只股票的日K线数据")
        
        # 获取上一个交易日日期
        trade_date = context['ds']  # YYYY-MM-DD格式
        
        success_count = 0
        failed_count = 0
        
        for stock_code in stock_list:
            try:
                # 调用Celery异步任务采集并存储
                collect_daily_kline.delay(
                    stock_code=stock_code,
                    start_date=trade_date,
                    end_date=trade_date
                )
                success_count += 1
                
            except Exception as e:
                logger.error(f"{stock_code} K线同步失败: {str(e)}")
                failed_count += 1
        
        return {
            'total_stocks': len(stock_list),
            'success': success_count,
            'failed': failed_count
        }
    
    task_sync_klines = PythonOperator(
        task_id='sync_daily_klines',
        python_callable=sync_daily_klines,
    )
    
    # Task 2: 更新指数成分股权重
    def sync_index_components(**context):
        """同步主要指数的成分股及权重变动"""
        from collectors.fundamental_collector import FundamentalCollector
        from etl.data_importer import ComponentDataImporter
        
        collector = FundamentalCollector()
        importer = ComponentDataImporter()
        
        # 主要指数列表
        index_codes = [
            '000300.SH',  # 沪深300
            '000905.SH',  # 中证500
            '000016.SH',  # 上证50
            '399006.SZ',  # 创业板指
            '399303.SZ',  # 国证1000
        ]
        
        results = {}
        for index_code in index_codes:
            try:
                components = collector.get_index_components(index_code)
                
                await importer.import_index_components(
                    json_data={
                        "index_code": index_code,
                        "components": components
                    },
                    index_code=index_code
                )
                results[index_code] = "success"
                
            except Exception as e:
                logger.error(f"{index_code} 成分股同步失败: {str(e)}")
                results[index_code] = f"failed: {str(e)}"
        
        return results
    
    task_sync_components = PythonOperator(
        task_id='sync_index_components',
        python_callable=sync_index_components,
    )
    
    # Task 3: 同步板块资金流向（汇总存入PostgreSQL）
    def sync_sector_fund_flow(**context):
        """同步板块资金流向历史记录"""
        from etl.data_importer import SectorFundFlowImporter
        from collectors.market_data_collector import MarketDataCollector
        
        collector = MarketDataCollector()
        importer = SectorFundFlowImporter()
        
        # 获取所有板块资金流向
        sector_flows = collector.get_sector_fund_flow()
        
        # 导入数据库（同时写入Redis缓存）
        asyncio.run(importer.import_sector_flow(
            sector_flows=sector_flows,
            cache_to_redis=True
        ))
        
        return {"sectors_imported": len(sector_flows)}
    
    task_sync_sector_flow = PythonOperator(
        task_id='sync_sector_fund_flow',
        python_callable=sync_sector_fund_flow,
    )
    
    # Task 4: 执行数据清洗（复权、异常值处理）
    def run_data_cleaning(**context):
        """
        对当日数据进行清洗：
        1. 复权处理（前复权/后复权）
        2. 异常值检测与修正
        3. 缺失值填充
        """
        from cleaners.price_adjuster import PriceAdjuster
        from cleaners.outlier_handler import OutlierHandler
        from infrastructure.database.timescale_models import TimescaleDBHelper
        
        adjuster = PriceAdjuster()
        outlier_handler = OutlierHandler()
        
        # 获取昨日日期范围
        yesterday = context['yesterday_ds']
        
        # 复权处理
        adjusted = adjuster.adjust_forward(
            table_name="stock_klines",
            start_date=yesterday,
            end_date=yesterday
        )
        
        # 异常值检测
        cleaned = outlier_handler.detect_and_handle(adjusted)
        
        logger.info(f"数据清洗完成: {len(cleaned)}条记录已处理")
        return {"cleaned_records": len(cleaned)}
    
    task_clean_data = PythonOperator(
        task_id='run_data_cleaning',
        python_callable=run_data_cleaning,
    )
    
    # Task 5: 数据质量检测与告警
    def check_data_quality(**context):
        """检测数据完整性，异常时发送告警"""
        from sqlalchemy import text
        from infrastructure.database.connection_pool import db_manager
        
        alerts = []
        
        async with db_manager.get_session() as session:
            # 检查1：缺失股票数（应有5000+只A股）
            result = await session.execute(text("""
                SELECT COUNT(DISTINCT stock_code) 
                FROM stock_klines 
                WHERE timestamp::date = :date
            """), {"date": context['ds']})
            
            stock_count = result.scalar() or 0
            if stock_count < 4500:  # 阈值：允许部分停牌股缺失
                alerts.append(f"股票数量不足: 实际{stock_count}只，预期>4500只")
            
            # 检查2：价格异常值（涨跌幅>±20%）
            result = await session.execute(text("""
                SELECT COUNT(*) FROM stock_klines 
                WHERE timestamp::date = :date
                AND ABS(change_pct) > 20
            """), {"date": context['ds']})
            
            anomaly_count = result.scalar() or 0
            if anomaly_count > 50:  # 正常情况下少数ST股可能超过10%
                alerts.append(f"发现{anomaly_count}条极端涨跌幅记录")
            
        if alerts:
            # 发送告警（邮件/Webhook）
            logger.warning("数据质量告警:\n" + "\n".join(alerts))
            # TODO: 集成Sentry/钉钉机器人等告警通道
            
        return {
            "stock_count": stock_count,
            "anomaly_count": anomaly_count,
            "alerts": alerts,
            "passed": len(alerts) == 0
        }
    
    task_quality_check = PythonOperator(
        task_id='check_data_quality',
        python_callable=check_data_quality,
    )
    
    # Task 6: AI 智能个股批量诊断打标任务 (Phase 5 离线因子生成流)
    def run_ai_stock_diagnosis_batch(**context):
        """
        调用“个股全景诊断流水线”，对自选股或头部A股进行扫描，
        由大模型根据当天的盘面及舆情综合研判，产生 ai_signal 和 ai_confidence 并持久化写入数据库
        """
        import asyncio
        from datetime import datetime
        from services.ai_workflow_engine import AIWorkflowEngine
        from collectors.eastmoney_api import MarketDataCollector
        from infrastructure.database.connection_pool import db_manager
        from infrastructure.database.timescale_models import StockKline
        import sqlalchemy as sa
        
        # 1. 获取全市场或头部股票代码列表
        collector = MarketDataCollector()
        try:
            stock_list = collector.get_all_stock_codes()
            # 为防止大批处理卡死及Token超支，我们优先对前50个热门股执行AI打标
            stock_list = stock_list[:50]
        except Exception as e:
            logger.warning(f"获取股票代码失败，使用默认列表: {e}")
            stock_list = ["600519.SH", "000858.SZ", "300750.SZ"]
            
        logger.info(f"开始批量执行 AI 个股全景诊断打标，共计 {len(stock_list)} 只股票")
        
        # 获取当前执行日期
        trade_date_str = context['ds']  # YYYY-MM-DD 格式
        trade_date = datetime.strptime(trade_date_str, '%Y-%m-%d').date()
        
        diagnoser = AIWorkflowEngine(mode="batch")
        
        async def process_stock(stock_code):
            try:
                # 剔除后缀
                raw_code = stock_code.split('.')[0]
                
                # 从 TimescaleDB 获取该股当天的日 K 线记录
                async with db_manager.get_session() as session:
                    query = sa.select(StockKline).where(
                        StockKline.stock_code == raw_code,
                        sa.text("timestamp::date = :date")
                    ).limit(1)
                    kline_res = await session.execute(query, {"date": trade_date})
                    kline_obj = kline_res.scalar_one_or_none()
                    
                    if not kline_obj:
                        logger.warning(f"股票 {stock_code} 在日期 {trade_date} 没有日K线记录，跳过打标")
                        return
                    
                    # 准备诊断包上下文
                    snapshot_data = {
                        "kline_data": [kline_obj.to_dict()],
                        "technical": {
                            "close": kline_obj.close_price,
                            "change_pct": kline_obj.change_pct or 0.0,
                            "rsi14": 50.0  # 默认占位
                        },
                        "fundamental": {
                            "ROE": 10.0,
                            "PE": 15.0,
                            "PB": 2.0
                        },
                        "sentiment": {
                            "sentiment_score": 0.1,
                            "summary": "股吧研判就绪"
                        },
                        "guba_posts": []
                    }
                
                # 调用大模型多智能体诊断流水线
                decision = await diagnoser.diagnose(stock_code, snapshot_data)
                
                # 提取研判结果
                ai_signal = decision.get("final_action", "HOLD")
                ai_confidence = float(decision.get("confidence", 0.5))
                
                # 将结果写入对应的 timescale 记录中
                async with db_manager.get_session() as session:
                    stmt = (
                        sa.update(StockKline)
                        .where(
                            StockKline.stock_code == raw_code,
                            sa.text("timestamp::date = :date")
                        )
                        .values(
                            ai_signal=ai_signal,
                            ai_confidence=ai_confidence
                        )
                    )
                    await session.execute(stmt)
                    await session.commit()
                
                logger.info(f"AI 诊断打标完成: {stock_code} -> 信号: {ai_signal}, 置信度: {ai_confidence}")
                
            except Exception as stock_err:
                logger.error(f"股票 {stock_code} AI 诊断打标失败: {str(stock_err)}")
        
        # 顺序执行（防止并发过大导致 API 限流或 Token 超支）
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        for code in stock_list:
            if loop.is_running():
                # 兼容在已有 Event Loop 中运行的情况
                import nest_asyncio
                nest_asyncio.apply()
            loop.run_until_complete(process_stock(code))
            
        return {"processed_stocks": len(stock_list)}

    task_ai_tagging = PythonOperator(
        task_id='run_ai_stock_diagnosis_batch',
        python_callable=run_ai_stock_diagnosis_batch,
    )
    
    # 定义任务依赖关系（DAG拓扑）
    task_sync_klines >> task_clean_data >> task_quality_check >> task_ai_tagging
    task_sync_components >> task_quality_check >> task_ai_tagging
    task_sync_sector_flow >> task_quality_check >> task_ai_tagging


# ============================================
# DAG 2: 盘中实时数据更新（高频）
# ============================================
with DAG(
    dag_id='realtime_intraday_update',
    default_args=default_args,
    description='交易时间内每5分钟实时更新板块资金流向和热门股票数据',
    schedule_interval='*/5 9-14 * * 1-5',  # 周一至周五 9:00-14:55 每5分钟
    start_date=days_ago(1),
    dagrun_timeout=timedelta(minutes=3),
    max_active_runs=1,
    tags=['realtime', 'intraday', 'cache'],
) as dag_realtime:
    
    def update_realtime_cache():
        """
        盘中实时更新Redis缓存：
        1. 板块资金流向排行（Top20）
        2. 热门个股涨幅榜
        3. 北向资金实时流向
        """
        from infrastructure.cache.redis_client import cache_manager
        from collectors.market_data_collector import MarketDataCollector
        
        collector = MarketDataCollector()
        
        # 1. 更新板块资金流向（缓存5分钟）
        sector_flows = collector.get_sector_fund_flow(top_n=20)
        asyncio.run(cache_manager.set(
            key="realtime:sector_fund_flow:top20",
            value=sector_flows,
            ttl=300
        ))
        
        # 2. 更新涨幅榜（缓存1分钟）
        top_gainers = collector.get_top_gainers(limit=50)
        asyncio.run(cache_manager.set(
            key="realtime:top_gainers",
            value=top_gainers,
            ttl=60
        ))
        
        # 3. 更新北向资金流向
        northbound_flow = collector.get_northbound_flow()
        asyncio.run(cache_manager.set(
            key="realtime:northbound_flow",
            value=northbound_flow,
            ttl=60
        ))
        
        logger.info(f"[{datetime.now()}] 实时缓存更新完成")
    
    task_realtime_update = PythonOperator(
        task_id='update_realtime_cache',
        python_callable=update_realtime_cache,
    )


# ============================================
# DAG 3: 季度财报数据同步
# ============================================
with DAG(
    dag_id='quarterly_fundamental_sync',
    default_args=default_args,
    description='季度财报披露期（4月/8月/10月）批量同步财务报表数据',
    schedule_interval=None,  # 手动触发或按需调度
    start_date=days_ago(1),
    max_active_runs=1,
    tags=['fundamental', 'financial-report', 'quarterly'],
) as dag_quarterly:
    
    def sync_financial_reports():
        """同步全市场A股财务报表"""
        from etl.tasks.celery_app import sync_financial_report
        from collectors.market_data_collector import MarketDataCollector
        
        collector = MarketDataCollector()
        stock_list = collector.get_all_stock_codes()
        
        for stock_code in stock_list:
            # 异步触发财务报表同步
            sync_financial_report.delay(
                stock_code=stock_code,
                report_type="quarterly"
            )
        
        logger.info(f"已提交{len(stock_list)}个财报同步任务")
    
    task_sync_reports = PythonOperator(
        task_id='sync_financial_reports',
        python_callable=sync_financial_reports,
    )


# ============================================
# DAG 4: 数据质量监控（每小时运行）
# ============================================
with DAG(
    dag_id='data_quality_monitor',
    default_args=default_args,
    description='持续监控系统数据质量，发现异常及时告警',
    schedule_interval='0 * * * *',  # 每小时整点执行
    start_date=days_ago(1),
    catchup=False,
    tags=['monitoring', 'quality', 'alert'],
) as dag_monitor:
    
    def monitor_data_health():
        """数据健康检查"""
        checks_passed = []
        checks_failed = []
        
        # 检查1：TimescaleDB连接状态
        try:
            from infrastructure.database.timescale_models import TimescaleDBHelper
            TimescaleDBHelper.check_connection()
            checks_passed.append("TimescaleDB连接正常")
        except Exception as e:
            checks_failed.append(f"TimescaleDB连接失败: {str(e)}")
        
        # 检查2：Redis缓存可用性
        try:
            redis_hook = RedisHook(redis_conn_id='redis_default')
            client = redis_hook.get_conn()
            client.ping()
            checks_passed.append("Redis缓存正常")
        except Exception as e:
            checks_failed.append(f"Redis连接失败: {str(e)}")
        
        # 检查3：最近1小时是否有新数据写入
        try:
            postgres_hook = PostgresHook(postgres_conn_id='postgres_default')
            result = postgres_hook.get_records("""
                SELECT COUNT(*) FROM etl_job_logs 
                WHERE status = 'success'
                AND end_time > NOW() - INTERVAL '1 hour'
            """)
            
            recent_jobs = result[0][0] if result else 0
            if recent_jobs > 0:
                checks_passed.append(f"最近1小时有{recent_jobs}个成功任务")
            else:
                checks_failed.append("最近1小时无成功ETL任务")
                
        except Exception as e:
            checks_failed.append(f"ETL日志查询失败: {str(e)}")
        
        # 输出报告
        print("\n" + "="*60)
        print(f"数据健康检查报告 [{datetime.now().strftime('%Y-%m-%d %H:%M')}]")
        print("="*60)
        
        for check in checks_passed:
            print(check)
        for check in checks_failed:
            print(check)
        
        if checks_failed:
            raise Exception(f"数据质量问题:\n" + "\n".join(checks_failed))
    
    task_health_check = PythonOperator(
        task_id='data_health_check',
        python_callable=monitor_data_health,
    )


__all__ = [
    'dag_daily',       # 每日盘后同步
    'dag_realtime',    # 盘中实时更新
    'dag_quarterly',   # 季度财报同步
    'dag_monitor',     # 数据质量监控
]
