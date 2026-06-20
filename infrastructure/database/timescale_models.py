"""
TimescaleDB 时序数据库模型 - 股票行情数据存储
针对Tick/分钟K线/日K线等高频时间序列数据优化
"""

from sqlalchemy import (
    Column, String, Float, Integer, BigInteger, DateTime,
    Boolean, Enum as SQLEnum, Index, UniqueConstraint, text
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

from infrastructure.database.connection_pool import Base
from schemas.data_contracts import StockStatus, MarketType, AdjustType, KLinePeriod


class StockKline(Base):
    """
    个股K线数据表（TimescaleDB Hypertable）
    
    特性：
    - 自动按时间分区（按月）
    - 7天后自动压缩，节省90%存储空间
    - 支持连续聚合预计算加速查询
    
    存储内容：
    - 日K线：全市场A股历史数据（1990年至今约1亿条）
    - 分钟K线：近3年数据（每只股票约10万条/年）
    - Tick数据：当日实时数据（每只股票约3000-5000条/天）
    """
    __tablename__ = "stock_klines"
    
    # 主键与索引字段
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), nullable=False, index=True, comment="股票代码")
    market = Column(
        SQLEnum(MarketType), 
        nullable=False, 
        comment="市场: SH/SZ/BJ"
    )
    
    # 时间戳（TimescaleDB分区键）
    timestamp = Column(
        DateTime(timezone=True), 
        nullable=False, 
        index=True,
        comment="交易时间"
    )
    period = Column(
        SQLEnum(KLinePeriod),
        nullable=False,
        default=KLinePeriod.DAILY,
        comment="K线周期: daily/5min/tick等"
    )
    
    # OHLCV核心数据
    open_price = Column(Float, nullable=False, comment="开盘价")
    high_price = Column(Float, nullable=False, comment="最高价")
    low_price = Column(Float, nullable=False, comment="最低价")
    close_price = Column(Float, nullable=False, comment="收盘价")
    
    volume = Column(Integer, nullable=False, default=0, comment="成交量(手)")
    turnover = Column(Float, nullable=False, default=0.0, comment="成交额(元)")
    
    # 衍生指标
    turnover_rate = Column(Float, comment="换手率(%)")
    amplitude = Column(Float, comment="振幅(%)")
    change_pct = Column(Float, comment="涨跌幅(%)")
    change_amount = Column(Float, comment="涨跌额")
    
    # 复权信息
    adj_factor = Column(Float, comment="复权因子")
    adjust_type = Column(
        SQLEnum(AdjustType),
        default=AdjustType.NONE,
        comment="复权类型"
    )
    
    # 状态标记
    status = Column(
        SQLEnum(StockStatus),
        default=StockStatus.NORMAL,
        comment="交易状态"
    )
    is_suspended = Column(Boolean, default=False, comment="是否停牌")
    
    # AI 研判数据段（离线打标因子）
    ai_signal = Column(String(10), nullable=True, comment="AI 研判信号: BUY/SELL/HOLD")
    ai_confidence = Column(Float, nullable=True, comment="AI 研判置信度")

    # 数据质量
    data_source = Column(String(50), default="eastmoney_api", comment="数据来源")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), onupdate=datetime.utcnow)
    
    # 复合唯一约束（防止重复插入）
    __table_args__ = (
        UniqueConstraint('stock_code', 'timestamp', 'period', name='uq_stock_kline'),
        Index('idx_kline_timestamp', 'timestamp'),  # 时间范围查询优化
        Index('idx_kline_stock_period', 'stock_code', 'period'),  # 按股票+周期查询
        {
            'comment': '个股K线时序数据表（TimescaleDB超表）'
        }
    )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'stock_code': self.stock_code,
            'market': self.market.value if self.market else None,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'period': self.period.value if self.period else None,
            'open_price': self.open_price,
            'high_price': self.high_price,
            'low_price': self.low_price,
            'close_price': self.close_price,
            'volume': self.volume,
            'turnover': self.turnover,
            'turnover_rate': self.turnover_rate,
            'amplitude': self.amplitude,
            'change_pct': self.change_pct,
            'status': self.status.value if self.status else None,
            'ai_signal': self.ai_signal,
            'ai_confidence': self.ai_confidence,
        }


class TickData(Base):
    """
    Tick级分笔成交数据表（超高频时序数据）
    
    用途：
    - Level2行情分析
    - 大单追踪算法
    - 高频量化策略回测
    
    数据量估算：
    - 活跃股票每日约3000-5000条tick
    - 全市场每日约500万-800万条
    - 年数据量约15亿-25亿条（需压缩存储）
    """
    __tablename__ = "tick_data"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), nullable=False, index=True)
    timestamp = Column(
        DateTime(timezone=True), 
        nullable=False,
        comment="精确到毫秒的时间戳"
    )
    
    price = Column(Float, nullable=False, comment="成交价")
    volume = Column(Integer, nullable=False, comment="成交量(手)")
    amount = Column(Float, nullable=False, comment="成交额(元)")
    
    direction = Column(
        String(10),
        nullable=False,
        comment="买卖方向: buy/sell/neutral"
    )
    
    # 盘口快照
    bid_price_1 = Column(Float, comment="买一价")
    ask_price_1 = Column(Float, comment="卖一价")
    bid_volume_1 = Column(Integer, comment="买一量")
    ask_volume_1 = Column(Integer, comment="卖一量")
    
    # 扩展字段（Level2深度数据）
    level2_data = Column(JSONB, comment="Level2十档盘口数据(JSON)")
    
    data_source = Column(String(50))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint('stock_code', 'timestamp', name='uq_tick'),
        Index('idx_tick_time_range', 'stock_code', 'timestamp'),
        {'comment': 'Tick分笔成交数据表'}
    )


# ============================================
# TimescaleDB 连续聚合视图（预计算常用指标）
# ============================================
class KlineAggregatedView:
    """
    预聚合视图定义 - 加速常见分析查询
    
    示例：
    - 日内均价(VWAP)
    - 5日/10日/20日均线
    - 成交量移动平均
    """
    
    @staticmethod
    def create_continuous_aggregate(db_engine):
        """创建连续聚合物化视图"""
        
        with db_engine.connect() as conn:
            # 1. 日K线 → 周K线聚合
            conn.execute(text("""
                CREATE MATERIALIZED VIEW IF NOT EXISTS kline_weekly_agg
                WITH (timescaledb.continuous) AS
                SELECT
                    stock_code,
                    time_bucket('1 week', timestamp) AS week_start,
                    first(open_price, timestamp) AS week_open,
                    last(close_price, timestamp) AS week_close,
                    max(high_price) AS week_high,
                    min(low_price) AS week_low,
                    sum(volume) AS total_volume,
                    sum(turnover) AS total_turnover
                FROM stock_klines
                WHERE period = 'daily'
                GROUP BY stock_code, time_bucket('1 week', timestamp);
            """))
            
            # 2. 分钟K线 → 日内VWAP计算
            conn.execute(text("""
                CREATE MATERIALIZED VIEW IF NOT EXISTS intraday_vwap
                WITH (timescaledb.continuous) AS
                SELECT
                    stock_code,
                    date_trunc('day', timestamp) AS trade_date,
                    sum(turnover) / NULLIF(sum(volume), 0) AS vwap,
                    avg(volume) AS avg_volume,
                    count(*) AS tick_count
                FROM stock_klines
                WHERE period IN ('1min', '5min')
                GROUP BY stock_code, date_trunc('day', timestamp);
            """))
            
            # 3. 设置刷新策略（每5分钟刷新一次）
            conn.execute(text("""
                SELECT add_continuous_aggregate_policy(
                    'kline_weekly_agg',
                    start_offset => INTERVAL '1 month',
                    end_offset => INTERVAL '1 hour',
                    schedule_interval => INTERVAL '1 day'
                );
                
                SELECT add_continuous_aggregate_policy(
                    'intraday_vwap',
                    start_offset => INTERVAL '3 hours',
                    end_offset => INTERVAL '5 minutes',
                    schedule_interval => INTERVAL '5 minutes'
                );
            """))
            
            conn.commit()


class TimescaleDBHelper:
    """TimescaleDB操作工具类"""
    
    @staticmethod
    async def create_hypertable(async_session, table_name: str):
        """将普通表转换为TimescaleDB超表"""
        from sqlalchemy import text
        
        async with async_session() as session:
            await session.execute(text(f"""
                SELECT create_hypertable(
                    '{table_name}', 
                    'timestamp',
                    if_not_exists => TRUE
                );
            """))
            await session.commit()
    
    @staticmethod
    async def add_compression_policy(
        async_session,
        table_name: str,
        compress_after_days: int = 7
    ):
        """添加自动压缩策略（节省90%存储）"""
        from sqlalchemy import text
        
        async with async_session() as session:
            await session.execute(text(f"""
                ALTER TABLE {table_name} SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby => 'stock_code',
                    timescaledb.compress_orderby => 'timestamp DESC'
                );
                
                SELECT add_compression_policy(
                    '{table_name}',
                    INTERVAL '{compress_after_days} days',
                    if_not_exists => TRUE
                );
            """))
            await session.commit()
    
    @staticmethod
    async def query_time_range(
        async_session,
        stock_code: str,
        start_time: datetime,
        end_time: datetime,
        period: KLinePeriod = KLinePeriod.DAILY,
        limit: int = 1000
    ) -> list:
        """
        高效查询时间范围数据
        利用TimescaleDB的时间分区索引优化性能
        """
        from sqlalchemy import select
        from .models import StockKline
        
        result = []
        async with async_session() as session:
            stmt = (
                select(StockKline)
                .where(
                    StockKline.stock_code == stock_code,
                    StockKline.period == period,
                    StockKline.timestamp >= start_time,
                    StockKline.timestamp <= end_time
                )
                .order_by(StockKline.timestamp.asc())
                .limit(limit)
            )
            
            query_result = await session.execute(stmt)
            for row in query_result.scalars().all():
                result.append(row.to_dict())
        
        return result


__all__ = [
    'StockKline', 
    'TickData',
    'KlineAggregatedView', 
    'TimescaleDBHelper'
]
