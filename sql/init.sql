-- ============================================
-- 东方财富智能投研系统 - 数据库初始化脚本
-- 在PostgreSQL + TimescaleDB首次启动时自动执行
-- ============================================

-- 启用TimescaleDB扩展
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- 创建应用数据库（如果不存在）
CREATE DATABASE dongfangcaifu_quant;
\c dongfangcaifu_quant

-- ============================================
-- 1. 时序数据表（TimescaleDB Hypertable）
-- ============================================

-- 1.1 个股K线数据表
CREATE TABLE IF NOT EXISTS stock_klines (
    id BIGSERIAL PRIMARY KEY,
    stock_code VARCHAR(10) NOT NULL,
    market VARCHAR(5) NOT NULL DEFAULT 'SH',
    
    -- 时间戳（分区键）
    timestamp TIMESTAMPTZ NOT NULL,
    period VARCHAR(10) NOT NULL DEFAULT 'daily',
    
    -- OHLCV核心字段
    open_price FLOAT NOT NULL,
    high_price FLOAT NOT NULL,
    low_price FLOAT NOT NULL,
    close_price FLOAT NOT NULL,
    
    volume INTEGER NOT NULL DEFAULT 0,
    turnover FLOAT NOT NULL DEFAULT 0.0,
    
    -- 衍生指标
    turnover_rate FLOAT,
    amplitude FLOAT,
    change_pct FLOAT,
    change_amount FLOAT,
    
    -- 复权信息
    adj_factor FLOAT,
    adjust_type VARCHAR(10) DEFAULT 'none',
    
    -- 状态标记
    status VARCHAR(15) DEFAULT 'normal',
    is_suspended BOOLEAN DEFAULT FALSE,
    
    -- 数据质量
    data_source VARCHAR(50) DEFAULT 'eastmoney_api',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ,
    
    -- 约束
    CONSTRAINT uq_stock_kline UNIQUE (stock_code, timestamp, period)
);

-- 创建索引
CREATE INDEX idx_kline_stock_code ON stock_klines(stock_code);
CREATE INDEX idx_kline_timestamp ON stock_klines(timestamp);
CREATE INDEX idx_kline_period ON stock_klines(period);
CREATE INDEX idx_kline_stock_period ON stock_klines(stock_code, period);

-- 转换为TimescaleDB超表（按时间自动分区）
SELECT create_hypertable('stock_klines', 'timestamp', 
                        if_not_exists => TRUE,
                        partitioning_column => 'stock_code');

-- 设置压缩策略（7天后自动压缩，节省90%存储）
ALTER TABLE stock_klines SET (
    timescaledb.compress,
    timescaledb.compress_segmentby => 'stock_code',
    timescaledb.compress_orderby => 'timestamp DESC'
);

SELECT add_compression_policy('stock_klines', INTERVAL '7 days');

-- 1.2 Tick分笔成交数据表
CREATE TABLE IF NOT EXISTS tick_data (
    id BIGSERIAL PRIMARY KEY,
    stock_code VARCHAR(10) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    
    price FLOAT NOT NULL,
    volume INTEGER NOT NULL,
    amount FLOAT NOT NULL,
    
    direction VARCHAR(10) NOT NULL,
    bid_price_1 FLOAT,
    ask_price_1 FLOAT,
    bid_volume_1 INTEGER,
    ask_volume_1 INTEGER,
    
    level_data JSONB,
    data_source VARCHAR(50),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    CONSTRAINT uq_tick UNIQUE (stock_code, timestamp)
);

SELECT create_hypertable('tick_data', 'timestamp', 
                        if_not_exists => TRUE);

-- ============================================
-- 2. 关系型数据表（PostgreSQL）
-- ============================================

-- 2.1 指数定义表
CREATE TABLE IF NOT EXISTS index_definitions (
    id SERIAL PRIMARY KEY,
    index_code VARCHAR(20) UNIQUE NOT NULL,
    index_name VARCHAR(50) NOT NULL,
    index_name_en VARCHAR(100),
    
    index_type VARCHAR(20),
    market VARCHAR(5),
    base_date DATE,
    base_point FLOAT DEFAULT 1000.0,
    
    publisher VARCHAR(50),
    description TEXT,
    
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ
);

-- 2.2 指数成分股权重表
CREATE TABLE IF NOT EXISTS index_components (
    id BIGSERIAL PRIMARY KEY,
    
    index_code VARCHAR(20) NOT NULL REFERENCES index_definitions(index_code),
    stock_code VARCHAR(10) NOT NULL,
    stock_name VARCHAR(20),
    market VARCHAR(5) NOT NULL,
    
    weight NUMERIC(8,4) NOT NULL,
    weight_date DATE NOT NULL,
    
    industry_sw_l1 VARCHAR(20),
    industry_sw_l2 VARCHAR(30),
    industry_sw_l3 VARCHAR(30),
    
    total_market_cap FLOAT,
    circulating_market_cap FLOAT,
    pe_ttm FLOAT,
    pb FLOAT,
    
    version INTEGER DEFAULT 1,
    effective_date DATE NOT NULL,
    expire_date DATE,
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ,
    
    CONSTRAINT uq_index_component UNIQUE (index_code, stock_code, effective_date)
);

CREATE INDEX idx_component_weight ON index_components(index_code, weight_date, weight);
CREATE INDEX idx_component_industry ON index_components(industry_sw_l1);

-- 2.3 板块定义表
CREATE TABLE IF NOT EXISTS sectors (
    id SERIAL PRIMARY KEY,
    sector_code VARCHAR(10) UNIQUE NOT NULL,
    sector_name VARCHAR(50) NOT NULL,
    
    sector_type VARCHAR(10) NOT NULL CHECK (sector_type IN ('industry', 'concept', 'region')),
    parent_sector_code VARCHAR(10) REFERENCES sectors(sector_code),
    
    stocks_count INTEGER DEFAULT 0,
    description TEXT,
    tags JSONB DEFAULT '[]',
    
    sort_order INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ
);

-- 2.4 板块资金流向表
CREATE TABLE IF NOT EXISTS sector_fund_flows (
    id BIGSERIAL PRIMARY KEY,
    
    sector_code VARCHAR(10) REFERENCES sectors(sector_code),
    sector_name VARCHAR(50),
    
    timestamp TIMESTAMPTZ NOT NULL,
    trade_date DATE NOT NULL,
    
    main_net_inflow FLOAT DEFAULT 0.0,
    main_inflow FLOAT DEFAULT 0.0,
    main_outflow FLOAT DEFAULT 0.0,
    
    super_large_net_inflow FLOAT,
    large_net_inflow FLOAT,
    medium_net_inflow FLOAT,
    small_net_inflow FLOAT,
    
    change_pct FLOAT DEFAULT 0.0,
    turnover_rate FLOAT,
    
    lead_stock_code VARCHAR(10),
    lead_stock_change FLOAT,
    
    data_source VARCHAR(50) DEFAULT 'eastmoney_realtime',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_sector_flow_date ON sector_fund_flows(sector_code, trade_date);

-- 2.5 个股基本信息表
CREATE TABLE IF NOT EXISTS stock_basic_info (
    stock_code VARCHAR(10) PRIMARY KEY,
    stock_name VARCHAR(20) NOT NULL,
    stock_name_abbr VARCHAR(10),
    
    market VARCHAR(5) NOT NULL,
    list_date DATE,
    delist_date DATE,
    
    industry_sw_l1 VARCHAR(20),
    industry_sw_l2 VARCHAR(30),
    industry_citic_l1 VARCHAR(20),
    
    company_full_name VARCHAR(100),
    english_name VARCHAR(150),
    province VARCHAR(20),
    city VARCHAR(20),
    
    status VARCHAR(10) DEFAULT 'normal',
    is_st BOOLEAN DEFAULT FALSE,
    
    total_shares BIGINT,
    circulating_shares BIGINT,
    
    updated_at TIMESTAMPTZ
);

-- 2.6 财务报表数据表
CREATE TABLE IF NOT EXISTS financial_reports (
    id BIGSERIAL PRIMARY KEY,
    
    stock_code VARCHAR(10) REFERENCES stock_basic_info(stock_code),
    report_period VARCHAR(10) NOT NULL,
    report_type VARCHAR(10) NOT NULL CHECK (report_type IN ('balance', 'income', 'cashflow')),
    report_date DATE,
    publish_date DATE,
    
    -- 利润表
    total_revenue FLOAT,
    revenue_yoy_growth FLOAT,
    net_profit FLOAT,
    net_profit_yoy_growth FLOAT,
    gross_profit_margin FLOAT,
    net_profit_margin FLOAT,
    
    -- 资产负债表
    total_assets FLOAT,
    total_liabilities FLOAT,
    equity FLOAT,
    debt_ratio FLOAT,
    current_ratio FLOAT,
    
    -- 现金流量表
    operating_cash_flow FLOAT,
    free_cash_flow FLOAT,
    
    -- 每股指标
    eps FLOAT,
    bps FLOAT,
    roe FLOAT,
    roa FLOAT,
    
    audit_opinion VARCHAR(50),
    data_source VARCHAR(50) DEFAULT 'eastmoney',
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    CONSTRAINT uq_financial_report UNIQUE (stock_code, report_period, report_type)
);

CREATE INDEX idx_report_period ON financial_reports(report_period, report_type);

-- 2.7 ETL任务日志表
CREATE TABLE IF NOT EXISTS etl_job_logs (
    id BIGSERIAL PRIMARY KEY,
    job_id UUID UNIQUE NOT NULL,
    job_name VARCHAR(100) NOT NULL,
    
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ,
    
    status VARCHAR(20) NOT NULL CHECK (status IN ('running', 'success', 'failed', 'partial_success')),
    
    records_processed INTEGER DEFAULT 0,
    records_failed INTEGER DEFAULT 0,
    duration_seconds FLOAT,
    
    error_message TEXT,
    result_summary JSONB,
    
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_etl_job_status ON etl_job_logs(status);
CREATE INDEX idx_etl_job_start ON etl_job_logs(start_time);

-- 2.8 数据质量告警表
CREATE TABLE IF NOT EXISTS data_quality_alerts (
    id BIGSERIAL PRIMARY KEY,
    alert_type VARCHAR(50) NOT NULL,
    table_name VARCHAR(50) NOT NULL,
    
    severity VARCHAR(10),
    message TEXT NOT NULL,
    
    affected_records_count INTEGER,
    detected_at TIMESTAMPTZ DEFAULT NOW(),
    
    resolved BOOLEAN DEFAULT FALSE,
    resolved_at TIMESTAMPTZ,
    resolution_note TEXT
);

-- ============================================
-- 3. 连续聚合视图（预计算加速查询）
-- ============================================

-- 3.1 日K线 → 周K线聚合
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
    sum(turnover) AS total_turnover,
    avg(turnover_rate) AS avg_turnover_rate
FROM stock_klines
WHERE period = 'daily'
GROUP BY stock_code, time_bucket('1 week', timestamp);

-- 3.2 分钟K线 → 日内VWAP计算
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

-- 设置连续聚合刷新策略
SELECT add_continuous_aggregate_policy(
    'kline_weekly_agg',
    start_offset => INTERVAL '1 month',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

SELECT add_continuous_aggregate_policy(
    'intraday_vwap',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE
);

-- ============================================
-- 4. 初始数据插入（示例指数定义）
-- ============================================

INSERT INTO index_definitions (index_code, index_name, index_type, market, publisher) VALUES
('000300.SH', '沪深300', 'market', 'SH', '中证'),
('000905.SH', '中证500', 'market', 'SH', '中证'),
('000016.SH', '上证50', 'market', 'SH', '上交所'),
('399006.SZ', '创业板指', 'market', 'SZ', '深交所'),
('399303.SZ', '国证1000', 'market', 'SZ', '国证')
ON CONFLICT (index_code) DO NOTHING;

-- 初始板块分类
INSERT INTO sectors (sector_code, sector_name, sector_type, description) VALUES
('BK0425', '白酒', 'industry', '白酒制造行业'),
('BK0473', '新能源汽车', 'concept', '新能源汽车产业链'),
('BK0486', '人工智能', 'concept', 'AI技术与应用')
ON CONFLICT (sector_code) DO NOTHING;

-- ============================================
-- 5. 性能优化：创建常用查询的索引提示
-- ============================================

-- 查询某股票最近N天K线（利用时间分区）
COMMENT ON COLUMN stock_klines.timestamp IS 
    'Partition key: queries filtering by time range will be optimized by TimescaleDB';

-- 查询板块资金流向排行
CREATE INDEX IF NOT EXISTS idx_sector_flow_main 
ON sector_fund_flows(trade_date DESC, main_net_inflow DESC NULLS LAST)
WHERE trade_date >= CURRENT_DATE - INTERVAL '30 days';

-- 完成提示
DO $$
BEGIN
    RAISE NOTICE '数据库初始化完成！';
    RAISE NOTICE '   - TimescaleDB扩展已启用';
    RAISE NOTICE '   - 已创建12张核心业务表';
    RAISE NOTICE '   - 时序表已启用自动分区与压缩';
    RAISE NOTICE '   - 连续聚合视图已配置';
END $$;
