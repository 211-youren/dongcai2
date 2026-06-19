import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

from config.settings import settings

Base = declarative_base()

class DatabaseManager:
    """异步数据库连接管理器 - 支持连接池和自动重连"""
    
    def __init__(self):
        self._engine = None
        self._session_factory = None
        
    async def init_db(self):
        """初始化数据库连接引擎"""
        self._engine = create_async_engine(
            settings.database_url,
            pool_size=settings.postgres_pool_size,
            max_overflow=settings.postgres_max_overflow,
            pool_pre_ping=True,  # 自动检测断开连接
            echo=settings.debug,
        )
        
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
        
        # 创建所有表（如果不存在）
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            
    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """获取数据库会话（上下文管理器）"""
        if not self._session_factory:
            await self.init_db()
            
        session = self._session_factory()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
    
    async def close(self):
        """关闭数据库连接"""
        if self._engine:
            await self._engine.dispose()


# 全局数据库管理器实例
db_manager = DatabaseManager()


async def get_db():
    """FastAPI依赖注入：获取数据库会话"""
    async with db_manager.get_session() as session:
        yield session


# TimescaleDB专用操作类
class TimescaleDBManager(DatabaseManager):
    """TimescaleDB时序数据库管理器 - 针对股票行情数据优化"""
    
    async def enable_timescaledb_extension(self):
        """启用TimescaleDB扩展"""
        async with self.get_session() as session:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))
            await session.commit()
    
    async def create_hypertable(
        self,
        table_name: str,
        time_column: str = "timestamp",
        partition_by_column: Optional[str] = None
    ):
        """创建TimescaleDB超表（自动分区）"""
        async with self.get_session() as session:
            if partition_by_column:
                query = f"""
                    SELECT create_hypertable(
                        '{table_name}', 
                        '{time_column}',
                        partitioning_column => '{partition_by_column}'
                    );
                """
            else:
                query = f"SELECT create_hypertable('{table_name}', '{time_column}');"
                
            await session.execute(text(query))
            await session.commit()
    
    async def add_compression_policy(
        self,
        table_name: str,
        compress_after_days: int = 7
    ):
        """添加数据压缩策略（节省90%存储空间）"""
        async with self.get_session() as session:
            query = f"""
                ALTER TABLE {table_name} SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby => 'stock_code'
                );
                SELECT add_compression_policy(
                    '{table_name}', 
                    INTERVAL '{compress_after_days} days'
                );
            """
            await session.execute(text(query))
            await session.commit()


# 时序数据库实例
timescaledb_manager = TimescaleDBManager()
