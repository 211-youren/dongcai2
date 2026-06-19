"""
Celery Application Configuration
================================

配置说明：
- Broker: Redis (消息队列)
- Backend: Redis (结果存储)
- 序列化: JSON (便于调试和跨语言)

使用方式：
    # 启动 Worker
    celery -A etl.tasks.celery_app worker --loglevel=info --pool=solo
    
    # 启动 Beat (定时任务调度器)
    celery -A etl.tasks.celery_app beat --loglevel=info
    
    # 监控 Flower (可选)
    flower -A etl.tasks.celery_app --port=5555
"""

import os
from celery import Celery
from loguru import logger

# 设置 Django settings (如果需要)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# 创建 Celery 实例
celery_app = Celery(
    'dongfangcaifu_etl',
    broker=os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
    backend=os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/1'),
)

# ====== Celery 配置 ======
celery_app.conf.update(
    # ====== 基础配置 ======
    task_serializer='json',
    result_serializer='json',
    accept_content=['json'],
    timezone='Asia/Shanghai',
    enable_utc=True,
    
    # ====== 任务配置 ======
    task_track_started=True,          # 追踪任务开始时间
    task_time_limit=300,              # 单个任务超时时间（5分钟）
    task_soft_time_limit=240,         # 软超时（4分钟，触发 SoftTimeLimitExceeded）
    task_acks_late=True,              # 任务完成后才确认（防止任务丢失）
    task_reject_on_worker_lost=True,  # Worker断开时拒绝任务
    
    # ====== Worker 配置 ======
    worker_prefetch_multiplier=1,     # 预取任务数（避免阻塞）
    worker_concurrency=4,             # 并发数（根据CPU核心数调整）
    
    # ====== 结果配置 ======
    result_expires=3600,              # 结果过期时间（1小时）
    result_backend_transport_options={
        'retry_policy': {
            'timeout': 5.0,
            'max_retries': 3,
        }
    },
    
    # ====== 任务路由（可选）=====
    task_routes={
        'etl.tasks.sentiment_tasks.*': {'queue': 'llm_analysis'},
        'etl.tasks.data_collection.*': {'queue': 'data_collection'},
        'etl.tasks.notification.*': {'queue': 'notifications'},
    },
    
    # ====== 速率限制 ======
    task_annotations={
        'etl.tasks.sentiment_tasks.analyze_guba_posts_batch': {
            'rate_limit': '20/m',      # 每分钟最多20次LLM请求
            'max_retries': 3,          # 最大重试次数
            'default_retry_delay': 60,  # 默认重试延迟（秒）
        },
    },
    
    # ====== Beat 定时任务配置（可选）=====
    beat_schedule={
        # 每天盘后自动采集并分析热门股票
        'collect-and-analyze-hot-stocks': {
            'task': 'etl.tasks.sentiment_tasks.daily_sentiment_analysis',
            'schedule': 15.5 * 3600,   # 每天15:30执行（收盘后30分钟）
            'args': (),
            'kwargs': {},
        },
    },
)


# ====== 自动发现任务 ======
celery_app.autodiscover_tasks(['etl.tasks'])


@celery_app.task(bind=True)
def debug_task(self):
    """调试任务 - 测试Celery是否正常工作"""
    print(f'Request: {self.request!r}')
    return f'Celery Worker is running! Task ID: {self.request.id}'


# ====== 启动信号处理 ======
from celery.signals import worker_init, task_prerun, task_success, task_failure


@worker_init.connect
def worker_init_handler(**kwargs):
    """Worker初始化时的回调"""
    logger.info("ETL Worker initialized successfully")


@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, **kwargs):
    """任务开始前的回调"""
    logger.debug(f"Task {task.name}[{task_id}] starting...")


@task_success.connect
def task_success_handler(sender=None, task_id=None, result=None, **kwargs):
    """任务成功完成的回调"""
    logger.info(f"Task {sender.name}[{task_id}] completed successfully")


@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, **kwargs):
    """任务失败的回调"""
    logger.error(f"Task {sender.name}[{task_id}] failed: {exception}")


if __name__ == '__main__':
    # 直接运行测试
    from celery import current_app
    logger.info(f"Celery App: {current_app}")
    logger.info(f"Broker URL: {current_app.conf.broker_url}")
    logger.info(f"Backend URL: {current_app.conf.result_backend}")
