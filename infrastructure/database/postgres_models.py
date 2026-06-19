"""
PostgreSQL 关系型数据库模型 - 基本面与板块数据存储
用于复杂联表查询、事务一致性保证
"""

from sqlalchemy import (
    Column, String, Float, Integer, BigInteger, DateTime, Date,
    Boolean, Text, Enum as SQLEnum, ForeignKey, Index, UniqueConstraint,
    Numeric
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

from infrastructure.database.connection_pool import Base
from schemas.data_contracts import MarketType


# ============================================
# 1. 成分股相关表
# ============================================
class IndexDefinition(Base):
    """
    指数定义表
    存储沪深300、中证500、创业板指等指数的基本信息
    """
    __tablename__ = "index_definitions"
    
    id = Column(Integer, primary_key=True)
    index_code = Column(String(20), unique=True, nullable=False, comment="指数代码")
    index_name = Column(String(50), nullable=False, comment="指数名称")
    index_name_en = Column(String(100), comment="英文名称")
    
    # 指数分类
    index_type = Column(String(20), comment="类型: market/sector/theme/strategy")
    exchange = Column(SQLEnum(MarketType), comment="交易所")
    base_date = Column(Date, comment="基期日期")
    base_point = Column(Float, default=1000.0, comment="基点")
    
    # 发布机构
    publisher = Column(String(50), comment="发布机构: CSI(中证)/SSE(上交所)")
    description = Column(Text, comment="指数描述")
    
    # 当前状态
    is_active = Column(Boolean, default=True, comment="是否仍在维护")
    created_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True))


class IndexComponent(Base):
    """
    指数成分股权重表
    
    特性：
    - 支持时间序列查询（历史成分股变动）
    - 权重总和校验（=100%）
    - 行业分布统计加速字段
    
    数据量：
    - 常见指数约300-800只成分股
    - 全市场约200+个重要指数
    - 历史记录约每年更新4-12次
    """
    __tablename__ = "index_components"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    
    # 关联指数
    index_code = Column(
        String(20), 
        ForeignKey('index_definitions.index_code'),
        nullable=False, 
        index=True,
        comment="所属指数代码"
    )
    
    # 股票信息
    stock_code = Column(String(10), nullable=False, index=True, comment="股票代码")
    stock_name = Column(String(20), comment="股票名称")
    market = Column(SQLEnum(MarketType), nullable=False)
    
    # 权重信息
    weight = Column(Numeric(8, 4), nullable=False, comment="权重(%)")
    weight_date = Column(Date, nullable=False, comment="权重计算日期")
    
    # 行业分类（冗余存储，避免频繁JOIN）
    industry_sw_l1 = Column(String(20), index=True, comment="申万一级行业")
    industry_sw_l2 = Column(String(30), comment="申万二级行业")
    industry_sw_l3 = Column(String(30), comment="申万三级行业")
    
    # 市值快照（加速排序查询）
    total_market_cap = Column(Float, comment="总市值(亿元)")
    circulating_market_cap = Column(Float, comment="流通市值(亿元)")
    pe_ttm = Column(Float, comment="市盈率(TTM)")
    pb = Column(Float, comment="市净率")
    
    # 版本管理（支持历史回溯）
    version = Column(Integer, default=1, comment="版本号")
    effective_date = Column(Date, nullable=False, comment="生效日期")
    expire_date = Column(Date, comment="失效日期(None表示当前有效)")
    
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), onupdate=datetime.utcnow)
    
    # 约束：同一指数同一时间，每只股票只出现一次
    __table_args__ = (
        UniqueConstraint('index_code', 'stock_code', 'effective_date', 
                        name='uq_index_component'),
        Index('idx_component_weight', 'index_code', 'weight_date', 'weight'),
        {'comment': '指数成分股权重表'}
    )
    
    def to_dict(self) -> dict:
        return {
            'stock_code': self.stock_code,
            'stock_name': self.stock_name,
            'weight': float(self.weight) if self.weight else None,
            'industry': self.industry_sw_l1,
            'market_cap': self.total_market_cap,
            'pe_ttm': self.pe_ttm,
        }


# ============================================
# 2. 板块相关表
# ============================================
class Sector(Base):
    """
    板块定义表
    包括行业板块、概念板块、地域板块三大类
    """
    __tablename__ = "sectors"
    
    id = Column(Integer, primary_key=True)
    sector_code = Column(String(10), unique=True, nullable=False, comment="板块代码")
    sector_name = Column(String(50), nullable=False, comment="板块名称")
    
    sector_type = Column(
        String(10),
        nullable=False,
        index=True,
        comment="类型: industry(行业)/concept(概念)/region(地域)"
    )
    
    parent_sector_code = Column(
        String(10), 
        ForeignKey('sectors.sector_code'), 
        comment="父级板块"
    )
    
    stocks_count = Column(Integer, default=0, comment="包含股票数量")
    description = Column(Text, comment="板块描述")
    tags = Column(JSONB, default=list, comment="标签列表")
    
    sort_order = Column(Integer, default=0, comment="显示顺序")
    is_active = Column(Boolean, default=True)
    
    created_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True))


class SectorStockMapping(Base):
    """板块-股票映射关系表"""
    __tablename__ = "sector_stock_mappings"
    
    id = Column(BigInteger, primary_key=True)
    sector_code = Column(
        String(10), 
        ForeignKey('sectors.sector_code'),
        nullable=False, 
        index=True
    )
    stock_code = Column(String(10), nullable=False, index=True)
    added_date = Column(Date, default=lambda: datetime.utcnow().date())
    
    __table_args__ = (
        UniqueConstraint('sector_code', 'stock_code', name='uq_sector_stock'),
    )


class SectorFundFlow(Base):
    """
    板块资金流向表（PostgreSQL持久化 + Redis实时缓存）
    
    更新策略：
    - 盘中(9:30-15:00): 每5分钟更新一次 → Redis缓存
    - 盘后: 汇总存入PostgreSQL作为历史记录
    """
    __tablename__ = "sector_fund_flows"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    sector_code = Column(
        String(10), 
        ForeignKey('sectors.sector_code'),
        nullable=False, 
        index=True
    )
    sector_name = Column(String(50))
    
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True, comment="交易日期")
    
    # 主力资金
    main_net_inflow = Column(Float, default=0.0, comment="主力净流入(万元)")
    main_inflow = Column(Float, default=0.0, comment="主力流入(万元)")
    main_outflow = Column(Float, default=0.0, comment="主力流出(万元)")
    
    # 分档资金流向
    super_large_net_inflow = Column(Float, comment="超大单净流入")
    large_net_inflow = Column(Float, comment="大单净流入")
    medium_net_inflow = Column(Float, comment="中单净流入")
    small_net_inflow = Column(Float, comment="小单净流入")
    
    # 板块表现
    change_pct = Column(Float, default=0.0, comment="涨跌幅(%)")
    turnover_rate = Column(Float, comment="换手率(%)")
    
    lead_stock_code = Column(String(10), comment="领涨股代码")
    lead_stock_change = Column(Float, comment="领涨股涨幅")
    
    data_source = Column(String(50), default="eastmoney_realtime")
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    __table_args__ = (
        Index('idx_sector_flow_date', 'sector_code', 'trade_date'),
        {'comment': '板块资金流向历史记录'}
    )


# ============================================
# 3. 个股基本面表
# ============================================
class StockBasicInfo(Base):
    """
    个股基本信息表（静态数据）
    上市信息、行业归属、交易状态等
    """
    __tablename__ = "stock_basic_info"
    
    stock_code = Column(String(10), primary_key=True, comment="股票代码")
    stock_name = Column(String(20), nullable=False, comment="股票名称")
    stock_name_abbr = Column(String(10), comment="拼音缩写")
    
    market = Column(SQLEnum(MarketType), nullable=False)
    list_date = Column(Date, comment="上市日期")
    delist_date = Column(Date, comment="退市日期(None表示未退市)")
    
    # 行业分类
    industry_sw_l1 = Column(String(20), index=True)
    industry_sw_l2 = Column(String(30))
    industry_citic_l1 = Column(String(20), comment="中信一级行业")
    
    # 公司属性
    company_full_name = Column(String(100), comment="公司全称")
    english_name = Column(String(150), comment="英文名")
    province = Column(String(20), comment="所在省份")
    city = Column(String(20), comment="所在城市")
    
    # 交易状态
    status = Column(String(10), default="normal", comment="normal/suspended/delisted")
    is_st = Column(Boolean, default=False, comment="是否ST")
    
    # 总股本等基本信息
    total_shares = Column(BigInteger, comment="总股本(万股)")
    circulating_shares = Column(BigInteger, comment="流通股本(万股)")
    
    updated_at = Column(DateTime(timezone=True), onupdate=datetime.utcnow)


class FinancialReport(Base):
    """
    财务报表数据表
    支持资产负债表、利润表、现金流量表三类报表
    """
    __tablename__ = "financial_reports"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    stock_code = Column(
        String(10), 
        ForeignKey('stock_basic_info.stock_code'),
        nullable=False, 
        index=True
    )
    
    report_period = Column(String(10), nullable=False, index=True, comment="2023Q3/2023")
    report_type = Column(
        String(10), 
        nullable=False,
        comment="balance/income/cashflow"
    )
    report_date = Column(Date, comment="报告期截止日")
    publish_date = Column(Date, comment="披露日期")
    
    # 利润表核心指标
    total_revenue = Column(Float, comment="营业总收入(亿元)")
    revenue_yoy_growth = Column(Float, comment="营收同比增速(%)")
    net_profit = Column(Float, comment="净利润(亿元)")
    net_profit_yoy_growth = Column(Float, comment="净利润同比增速(%)")
    gross_profit_margin = Column(Float, comment="毛利率(%)")
    net_profit_margin = Column(Float, comment="净利率(%)")
    
    # 资产负债表指标
    total_assets = Column(Float, comment="总资产(亿元)")
    total_liabilities = Column(Float, comment="总负债(亿元)")
    equity = Column(Float, comment="股东权益(亿元)")
    debt_ratio = Column(Float, comment="资产负债率(%)")
    current_ratio = Column(Float, comment="流动比率")
    
    # 现金流量表指标
    operating_cash_flow = Column(Float, comment="经营现金流(亿元)")
    free_cash_flow = Column(Float, comment="自由现金流(亿元)")
    
    # 每股指标
    eps = Column(Float, comment="每股收益(EPS)")
    bps = Column(Float, comment="每股净资产(BPS)")
    roe = Column(Float, comment="净资产收益率(ROE, %)")
    roa = Column(Float, comment="总资产收益率(ROA, %)")
    
    # 审计信息
    audit_opinion = Column(String(50), comment="审计意见")
    data_source = Column(String(50), default="eastmoney")
    
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint('stock_code', 'report_period', 'report_type',
                        name='uq_financial_report'),
        Index('idx_report_period_type', 'report_period', 'report_type'),
        {'comment': '财务报表数据表'}
    )


class ShareholderInfo(Base):
    """股东信息表"""
    __tablename__ = "shareholder_info"
    
    id = Column(BigInteger, primary_key=True)
    stock_code = Column(String(10), nullable=False, index=True)
    end_date = Column(Date, nullable=False, comment="统计截止日期")
    
    total_shareholders = Column(Integer, comment="股东总数")
    top10_shareholders = Column(JSONB, comment="前十大股东JSON")
    
    institutional_holdings_pct = Column(Float, comment="机构持股比例(%)")
    northbound_holdings = Column(Float, comment="北向资金持股(万股)")
    
    created_at = Column(DateTime(timezone=True))


class DividendInfo(Base):
    """分红送转记录表"""
    __tablename__ = "dividend_info"
    
    id = Column(BigInteger, primary_key=True)
    stock_code = Column(String(10), nullable=False, index=True)
    
    record_date = Column(Date, nullable=False, comment="股权登记日")
    ex_dividend_date = Column(Date, comment="除权除息日")
    
    dividend_per_share = Column(Float, comment="每股分红(元)")
    bonus_shares_per_10 = Column(Float, comment="每10股送转数")
    
    dividend_year = Column(Integer, comment="分红年度")
    created_at = Column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint('stock_code', 'record_date', name='uq_dividend'),
    )


# ============================================
# 4. ETL任务日志表
# ============================================
class ETLJobLog(Base):
    """ETL任务执行日志"""
    __tablename__ = "etl_job_logs"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    job_id = Column(String(36), unique=True, nullable=False, comment="UUID")
    job_name = Column(String(100), nullable=False, index=True)
    
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True))
    
    status = Column(
        String(20), 
        nullable=False,
        comment="running/success/failed/partial_success"
    )
    
    records_processed = Column(Integer, default=0)
    records_failed = Column(Integer, default=0)
    duration_seconds = Column(Float)
    
    error_message = Column(Text)
    result_summary = Column(JSONB, comment="执行结果摘要JSON")
    
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class DataQualityAlert(Base):
    """数据质量告警记录"""
    __tablename__ = "data_quality_alerts"
    
    id = Column(BigInteger, primary_key=True)
    alert_type = Column(String(50), nullable=False, comment="missing_data/anomaly/delay")
    table_name = Column(String(50), nullable=False)
    
    severity = Column(String(10), comment="warning/error/critical")
    message = Column(Text, nullable=False)
    
    affected_records_count = Column(Integer)
    detected_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    
    resolved = Column(Boolean, default=False)
    resolved_at = Column(DateTime(timezone=True))
    resolution_note = Column(Text)


__all__ = [
    # 成分股
    'IndexDefinition', 'IndexComponent',
    
    # 板块
    'Sector', 'SectorStockMapping', 'SectorFundFlow',
    
    # 基本面
    'StockBasicInfo', 'FinancialReport', 
    'ShareholderInfo', 'DividendInfo',
    
    # ETL监控
    'ETLJobLog', 'DataQualityAlert',
]
