# 东方财富数据分析系统 - 标准数据契约 (Data Contract) v1.0 (Pydantic V2 Compatible)
# 定义所有模块的数据规范、字段类型、缺失值处理规则

from typing import Optional, List, Dict, Any
from datetime import datetime, date
from enum import Enum
from pydantic import BaseModel, Field, field_validator, model_validator


class StockStatus(str, Enum):
    """股票交易状态"""
    NORMAL = "normal"           # 正常交易
    SUSPENDED = "suspended"     # 停牌
    DELISTED = "delisted"       # 退市
    LIMIT_UP = "limit_up"      # 涨停
    LIMIT_DOWN = "limit_down"  # 跌停


class MarketType(str, Enum):
    """市场类型"""
    SH = "SH"   # 上海证券交易所
    SZ = "SZ"   # 深圳证券交易所
    BJ = "BJ"   # 北京证券交易所


class AdjustType(str, Enum):
    """复权类型"""
    NONE = "none"           # 不复权
    FORWARD = "forward"     # 前复权
    BACKWARD = "backward"   # 后复权


class KLinePeriod(str, Enum):
    """K线周期"""
    MINUTE_1 = "1min"
    MINUTE_5 = "5min"
    MINUTE_15 = "15min"
    MINUTE_30 = "30min"
    MINUTE_60 = "60min"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


# ============================================
# 1. 个股K线数据 Schema（时序数据）
# ============================================
class StockKlineItem(BaseModel):
    """
    单条K线数据 - 存入TimescaleDB
    支持日K/分钟K/Tick级数据
    """
    stock_code: str = Field(..., description="股票代码", example="600519")
    market: MarketType = Field(..., description="市场", example=MarketType.SH)
    
    timestamp: datetime = Field(..., description="时间戳（精确到秒）")
    period: KLinePeriod = Field(default=KLinePeriod.DAILY, description="K线周期")
    
    open_price: float = Field(..., ge=0, description="开盘价")
    high_price: float = Field(..., ge=0, description="最高价")
    low_price: float = Field(..., ge=0, description="最低价")
    close_price: float = Field(..., ge=0, description="收盘价")
    
    volume: int = Field(..., ge=0, description="成交量（手）")
    turnover: float = Field(..., ge=0, description="成交额（元）")
    
    turnover_rate: Optional[float] = Field(None, ge=0, le=100, description="换手率(%)")
    amplitude: Optional[float] = Field(None, ge=0, description="振幅(%)")
    change_pct: Optional[float] = Field(None, description="涨跌幅(%)")
    change_amount: Optional[float] = Field(None, description="涨跌额")
    
    status: StockStatus = Field(default=StockStatus.NORMAL, description="交易状态")
    
    # 复权相关字段
    adj_factor: Optional[float] = Field(None, gt=0, description="复权因子")
    adjust_type: AdjustType = Field(default=AdjustType.NONE, description="复权类型")
    
    # 数据质量标记
    is_suspended: bool = Field(default=False, description="是否停牌")
    data_source: str = Field(default="eastmoney_api", description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="入库时间")
    
    @field_validator('volume')
    @classmethod
    def validate_volume(cls, v, info):
        """成交量合理性校验"""
        if info and info.data:
            status_val = info.data.get('status', StockStatus.NORMAL)
            if v == 0 and status_val != StockStatus.SUSPENDED:
                raise ValueError("非停牌股票成交量不能为0")
        return v
    
    @model_validator(mode='after')
    def validate_price_range(self):
        """价格范围合理性校验"""
        high = self.high_price or 0
        low = self.low_price or 0
        op = self.open_price or 0
        cl = self.close_price or 0
        
        if high < low:
            raise ValueError("最高价不能低于最低价")
        if not (low <= op <= high):
            raise ValueError("开盘价必须在最高价和最低价之间")
        if not (low <= cl <= high):
            raise ValueError("收盘价必须在最高价和最低价之间")
        
        return self

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            date: lambda v: v.isoformat(),
        }


class TickData(BaseModel):
    """
    Tick级分笔成交数据 - 高频时序数据
    用于量化策略回测、Level2行情分析
    """
    stock_code: str
    timestamp: datetime  # 精确到毫秒
    
    price: float = Field(..., gt=0, description="成交价")
    volume: int = Field(..., gt=0, description="成交量（手）")
    amount: float = Field(..., gt=0, description="成交额")
    
    direction: str = Field(..., pattern="^(buy|sell|neutral)$", description="买卖方向")
    bid_price: Optional[float] = Field(None, description="买一价")
    ask_price: Optional[float] = Field(None, description="卖一价")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


# ============================================
# 2. 成分股数据 Schema（关系型数据）
# ============================================
class IndexComponent(BaseModel):
    """
    指数成分股信息 - 存入PostgreSQL
    如：沪深300、中证500的成分股列表
    """
    index_code: str = Field(..., description="指数代码", example="000300.SH")
    index_name: str = Field(..., description="指数名称", example="沪深300")
    
    stock_code: str = Field(..., description="股票代码")
    stock_name: str = Field(..., description="股票名称")
    market: MarketType
    
    weight: float = Field(..., ge=0, le=100, description="权重(%)")
    weight_date: date = Field(..., description="权重日期")
    
    # 行业分类
    industry_sw_l1: Optional[str] = Field(None, description="申万一级行业")
    industry_sw_l2: Optional[str] = Field(None, description="申万二级行业")
    industry_sw_l3: Optional[str] = Field(None, description="申万三级行业")
    
    # 基本面快照（冗余存储，加速查询）
    total_market_cap: Optional[float] = Field(None, description="总市值(亿元)")
    circulating_market_cap: Optional[float] = Field(None, description="流通市值(亿元)")
    pe_ttm: Optional[float] = Field(None, description="市盈率(TTM)")
    pb: Optional[float] = Field(None, description="市净率")
    
    # 数据版本管理
    version: int = Field(default=1, description="数据版本号")
    effective_date: date = Field(..., description="生效日期")
    expire_date: Optional[date] = Field(None, description="失效日期")
    updated_at: datetime = Field(default_factory=datetime.now)

    @field_validator('weight')
    @classmethod
    def validate_weight_sum(cls, v):
        """权重总和应在合理范围内（单个股票权重通常<10%）"""
        if v > 10:
            import warnings
            warnings.warn(f"单股权重过高: {v}%")
        return v


class IndexComponentBatch(BaseModel):
    """批量导入成分股数据"""
    index_code: str
    components: List[IndexComponent]
    total_weight: Optional[float] = None  # 权重总和校验
    
    @model_validator(mode='after')
    def check_total_weight(self):
        total = sum(c.weight for c in self.components)
        
        if abs(total - 100.0) > 0.01:  # 允许0.01误差
            raise ValueError(f"权重总和不等于100%: {total:.4f}")
        
        object.__setattr__(self, 'total_weight', total)
        return self


# ============================================
# 3. 板块数据 Schema（关系型+缓存）
# ============================================
class SectorInfo(BaseModel):
    """
    板块基本信息 - 存入PostgreSQL
    包括行业板块、概念板块、地域板块
    """
    sector_code: str = Field(..., description="板块代码", example="BK0425")
    sector_name: str = Field(..., description="板块名称", example="白酒")
    sector_type: str = Field(
        ..., 
        pattern="^(industry|concept|region)$",
        description="板块类型: industry(行业)/concept(概念)/region(地域)"
    )
    
    parent_sector_code: Optional[str] = Field(None, description="父级板块代码")
    stocks_count: int = Field(default=0, description="包含股票数量")
    
    # 板块描述与标签
    description: Optional[str] = Field(None, description="板块描述")
    tags: List[str] = Field(default=[], description="标签列表")
    
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class SectorFundFlow(BaseModel):
    """
    板块资金流向 - 实时缓存至Redis + 持久化至PostgreSQL
    更新频率：盘中每5分钟 / 盘后每小时
    """
    sector_code: str
    sector_name: str
    timestamp: datetime
    
    # 主力资金流向
    main_net_inflow: float = Field(..., description="主力净流入(万元)")
    main_inflow: float = Field(..., description="主力流入(万元)")
    main_outflow: float = Field(..., description="主力流出(万元)")
    
    # 超大单/大单/中单/小单
    super_large_net_inflow: Optional[float] = Field(None, description="超大单净流入")
    large_net_inflow: Optional[float] = Field(None, description="大单净流入")
    medium_net_inflow: Optional[float] = Field(None, description="中单净流入")
    small_net_inflow: Optional[float] = Field(None, description="小单净流入")
    
    # 板块表现
    change_pct: float = Field(..., description="板块涨跌幅(%)")
    turnover_rate: Optional[float] = Field(None, description="换手率(%)")
    lead_stock_code: Optional[str] = Field(None, description="领涨股代码")
    lead_stock_change: Optional[float] = Field(None, description="领涨股涨幅")
    
    # 排名信息
    rank_by_inflow: Optional[int] = Field(None, description="按净流入排名")
    rank_by_change: Optional[int] = Field(None, description="按涨幅排名")
    
    # 数据来源与时效性
    data_source: str = Field(default="eastmoney_realtime")
    is_trading_time: bool = Field(default=False, description="是否在交易时间内")


class SectorRanking(BaseModel):
    """板块排行数据（用于前端展示）"""
    ranking_date: date
    ranking_type: str = Field(..., pattern="^(inflow|change|turnover)$")
    sectors: List[SectorFundFlow]
    update_timestamp: datetime


# ============================================
# 4. 个股基本面数据 Schema（PostgreSQL）
# ============================================
class FinancialReport(BaseModel):
    """
    财务报表数据 - 存入PostgreSQL
    支持资产负债表、利润表、现金流量表
    """
    stock_code: str
    report_period: str = Field(..., description="报告期", example="2023Q3")  # 格式: YYYYQn 或 YYYY
    report_type: str = Field(..., pattern="^(balance|income|cashflow)$")
    
    # 关键财务指标
    total_revenue: Optional[float] = Field(None, description="营业总收入(亿元)")
    revenue_yoy_growth: Optional[float] = Field(None, description="营收同比增速(%)")
    
    net_profit: Optional[float] = Field(None, description="净利润(亿元)")
    net_profit_yoy_growth: Optional[float] = Field(None, description="净利润同比增速(%)")
    
    gross_profit_margin: Optional[float] = Field(None, description="毛利率(%)")
    net_profit_margin: Optional[float] = Field(None, description="净利率(%)")
    
    total_assets: Optional[float] = Field(None, description="总资产(亿元)")
    total_liabilities: Optional[float] = Field(None, description="总负债(亿元)")
    equity: Optional[float] = Field(None, description="股东权益(亿元)")
    
    operating_cash_flow: Optional[float] = Field(None, description="经营活动现金流(亿元)")
    free_cash_flow: Optional[float] = Field(None, description="自由现金流(亿元)")
    
    eps: Optional[float] = Field(None, description="每股收益(EPS)")
    bps: Optional[float] = Field(None, description="每股净资产(BPS)")
    roe: Optional[float] = Field(None, description="净资产收益率(ROE, %)")
    roa: Optional[float] = Field(None, description="总资产收益率(ROA, %)")
    
    debt_ratio: Optional[float] = Field(None, description="资产负债率(%)")
    current_ratio: Optional[float] = Field(None, description="流动比率")
    
    # 数据审计
    audit_opinion: Optional[str] = Field(None, description="审计意见")
    publish_date: Optional[date] = Field(None, description="披露日期")
    data_source: str = Field(default="eastmoney_fundamental")

    @field_validator('report_period')
    @classmethod
    def validate_report_period(cls, v):
        """校验报告期格式"""
        import re
        if not re.match(r'^\d{4}(Q[1-4])?$', v):
            raise ValueError("报告期格式错误，应为YYYY或YYYYQn格式")
        return v


class ShareholderInfo(BaseModel):
    """股东信息"""
    stock_code: str
    end_date: date
    
    total_shareholders: Optional[int] = Field(None, description="股东总数")
    top10_shareholders: List[Dict[str, Any]] = Field(default=[], description="前十大股东")
    
    institutional_holdings_pct: Optional[float] = Field(None, description="机构持股比例(%)")
    northbound_holdings: Optional[float] = Field(None, description="北向资金持股(万股)")


class DividendInfo(BaseModel):
    """分红送转信息"""
    stock_code: str
    record_date: date  # 股权登记日
    
    dividend_per_share: Optional[float] = Field(None, description="每股分红(元)")
    bonus_shares_per_10: Optional[float] = Field(None, description="每10股送转股数")
    ex_dividend_date: Optional[date] = Field(None, description="除权除息日")


# ============================================
# 5. 数据质量监控 Schema
# ============================================
class DataQualityReport(BaseModel):
    """数据质量检测报告"""
    table_name: str
    check_timestamp: datetime
    
    total_records: int
    null_rate_by_column: Dict[str, float]  # 各字段缺失率
    duplicate_count: int
    
    anomaly_records: List[Dict[str, Any]] = Field(default=[])
    quality_score: float = Field(..., ge=0, le=100, description="数据质量评分")
    
    passed_checks: List[str]
    failed_checks: List[str]
    
    action_required: bool = Field(default=False)


class ETLJobLog(BaseModel):
    """ETL任务执行日志"""
    job_id: str
    job_name: str
    start_time: datetime
    end_time: Optional[datetime]
    
    status: str = Field(..., pattern="^(running|success|failed|partial_success)$")
    records_processed: int = 0
    records_failed: int = 0
    
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None


# ============================================
# 全局配置：缺失值默认值映射表
# ============================================
DEFAULT_VALUES_MAP = {
    # 股票行情数据
    'turnover_rate': 0.0,
    'amplitude': 0.0,
    'change_pct': 0.0,
    'change_amount': 0.0,
    
    # 基本面数据（停牌/退市时为None，不填充0避免误导）
    'pe_ttm': None,
    'pb': None,
    'revenue_yoy_growth': None,
    
    # 资金流向
    'main_net_inflow': 0.0,
    'super_large_net_inflow': 0.0,
}

def get_default_value(field_name: str, stock_status: StockStatus = StockStatus.NORMAL) -> Any:
    """
    根据字段名和股票状态返回合适的默认值
    :param field_name: 字段名
    :param stock_status: 股票状态
    :return: 默认值
    """
    if stock_status in [StockStatus.SUSPENDED, StockStatus.DELISTED]:
        # 停牌/退市股票：数值型字段返回None（表示无数据），而非0
        return DEFAULT_VALUES_MAP.get(field_name, None)
    
    return DEFAULT_VALUES_MAP.get(field_name, None)


# ============================================
# 导出所有Schema类
# ============================================
__all__ = [
    # 枚举类型
    'StockStatus', 'MarketType', 'AdjustType', 'KLinePeriod',
    
    # 时序数据模型
    'StockKlineItem', 'TickData',
    
    # 成分股模型
    'IndexComponent', 'IndexComponentBatch',
    
    # 板块模型
    'SectorInfo', 'SectorFundFlow', 'SectorRanking',
    
    # 基本面模型
    'FinancialReport', 'ShareholderInfo', 'DividendInfo',
    
    # 监控模型
    'DataQualityReport', 'ETLJobLog',
    
    # 工具函数
    'get_default_value', 'DEFAULT_VALUES_MAP',
]
