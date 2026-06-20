import os
from typing import Optional
from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """应用全局配置 - 使用Pydantic进行类型校验和环境变量加载"""
    
    # 应用基础配置
    app_name: str = "dongfangcaifu-quant-system"
    app_env: str = Field(default="development", description="环境: development/staging/production")
    debug: bool = True
    secret_key: str = Field(default="change-me-in-production", description="JWT密钥")

    # PostgreSQL数据库配置
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = ""
    postgres_db: str = "dongfangcaifu_quant"
    postgres_pool_size: int = 20
    postgres_max_overflow: int = 10

    @property
    def database_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def database_url_sync(self) -> str:
        return f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    # TimescaleDB配置
    timescaledb_enabled: bool = True
    timescaledb_compress_after_days: int = 7
    timescaledb_compress_segment_by: str = "1month"

    # Redis缓存配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: Optional[str] = None
    redis_db: int = 0
    redis_max_connections: int = 50
    redis_cache_ttl_seconds: int = 300

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # Celery任务队列配置
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_serializer: str = "json"
    celery_result_serializer: str = "json"
    celery_accept_content: list = ["json"]
    celery_timezone: str = "Asia/Shanghai"
    celery_worker_concurrency: int = 8
    celery_worker_prefetch_multiplier: int = 4

    # MinIO对象存储配置
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_name: str = "dongfangcaifu-data"
    minio_secure: bool = False

    # 东方财富API配置
    eastmoney_base_url: str = "https://push2.eastmoney.com/api/qt"
    eastmoney_web_url: str = "https://data.eastmoney.com"
    eastmoney_request_interval: float = 0.5
    eastmoney_max_retries: int = 3
    eastmoney_timeout: int = 30

    # 东方财富妙想Skills API配置
    mx_apikey: str = ""
    mx_base_url: str = "https://mkapi2.dfcfs.com/finskillshub/api/claw"
    mx_daily_limit_query: int = 50
    mx_daily_limit_screen: int = 50
    mx_daily_limit_news: int = 50

    # 大模型路由配置 (Phase 5 Model Routing)
    # 个股全景诊断 (在线/高要求)
    online_llm_api_key: str = Field(default="", description="在线诊断LLM API Key")
    online_llm_base_url: str = Field(default="https://api.deepseek.com/v1", description="在线诊断LLM Base URL")
    online_llm_model: str = Field(default="deepseek-chat", description="在线诊断LLM模型")
    online_llm_max_concurrency: int = Field(default=3, description="在线诊断最大并发锁数")

    # Airflow离线批量打标 (离线/批量/特价)
    batch_llm_api_key: str = Field(default="", description="批量打标LLM API Key")
    batch_llm_base_url: str = Field(default="https://api.deepseek.com/v1", description="批量打标LLM Base URL")
    batch_llm_model: str = Field(default="deepseek-chat", description="批量打标LLM模型")
    batch_llm_max_concurrency: int = Field(default=5, description="批量打标最大并发锁数")

    # 日志配置
    log_level: str = "DEBUG"

    log_file_path: str = "./logs/app.log"
    log_rotation: str = "500 MB"
    log_retention: str = "10 days"

    # 数据质量监控阈值
    data_quality_missing_threshold: float = 0.05
    data_quality_delay_threshold_minutes: int = 60
    data_sync_failure_alert_count: int = 3

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra fields in .env file (airflow, sentry, etc.)


@lru_cache()
def get_settings() -> Settings:
    """获取全局配置单例（带缓存）"""
    return Settings()


settings = get_settings()
