"""
杜邦分析（DuPont Analysis）智能拆解模块

数学原理：
将ROE（净资产收益率）分解为驱动企业增长的"三驾马车"：

    ROE = 净利润率 × 资产周转率 × 权益乘数

展开公式：
    ROE = (净利润 / 营业收入) × (营业收入 / 总资产) × (总资产 / 股东权益)

三因子含义：
1. **净利润率** (Net Profit Margin) = 净利润 / 营业收入
   - 反映企业的盈利能力和成本控制水平
   - 越高说明产品/服务附加值高或成本控制好

2. **资产周转率** (Asset Turnover) = 营业收入 / 总资产
   - 反映企业的资产运营效率
   - 越高说明资产利用效率高，"轻资产"模式

3. **权益乘数** (Equity Multiplier) = 总资产 / 股东权益
   - 反映企业的财务杠杆程度
   - 越高说明债务融资比例高，风险越大但可能放大收益

TTM（Trailing Twelve Months）数据对齐：
- 财报数据按季度发布（Q1/Q2/Q3/Q4/年报）
- 市值和股价是实时变动的
- 需要将静态财务指标与动态市值联动计算动态PE/PB/ROE

工程实现要点：
- 自动识别财报类型（季度/年度）
- TTM滚动计算（最近4个季度求和）
- 缺失值插值（使用前值填充）
- 异常值检测（同比变动>100%标记警告）
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, date
from dataclasses import dataclass, field
from enum import Enum


class ReportType(str, Enum):
    """财报类型"""
    QUARTERLY_1 = "Q1"           # 一季报（1-3月）
    HALF_YEAR = "H1"             # 半年报（1-6月）
    QUARTERLY_3 = "Q3"           # 三季报（1-9月）
    ANNUAL = "A"                 # 年报（1-12月）
    UNKNOWN = "UNKNOWN"


class DuPontSignal(str, Enum):
    """杜邦分析信号"""
    HIGH_QUALITY = "high_quality"       # 高质量（高利润率+高周转+低杠杆）
    PROFIT_DRIVEN = "profit_driven"     # 利润驱动型（高净利率）
    EFFICIENCY_DRIVEN = "efficiency_driven"  # 效率驱动型（高周转率）
    LEVERAGE_DRIVEN = "leverage_driven"   # 杠杆驱动型（高权益乘数）
    LOW_QUALITY = "low_quality"         # 低质量（全维度偏低）
    DETERIORATING = "deteriorating"      # 恶化中（多因子下滑）


@dataclass
class DuPontFactors:
    """杜邦三因子"""
    net_profit_margin: float        # 净利率 (%)
    asset_turnover: float           # 资产周转率 (次)
    equity_multiplier: float        # 权益乘数 (倍)
    
    # 计算结果
    roe: float                     # ROE (%)
    
    # 元数据
    report_date: date
    data_source: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "net_profit_margin": round(self.net_profit_margin, 4),
            "asset_turnover": round(self.asset_turnover, 4),
            "equity_multiplier": round(self.equity_multiplier, 4),
            "roe": round(self.roe, 4),
            "report_date": str(self.report_date),
        }


@dataclass
class DuPontAnalysisResult:
    """完整的杜邦分析结果"""
    stock_code: str
    company_name: str
    
    # 当前期杜邦因子
    current_factors: DuPontFactors
    
    # 同比上期（用于趋势判断）
    previous_factors: Optional[DuPontFactors] = None
    
    # TTM版本（最近4个季度加权平均）
    ttm_factors: Optional[DuPontFactors] = None
    
    # 变动分析
    margin_change_pct: Optional[float] = None      # 净利率同比变化(%)
    turnover_change_pct: Optional[float] = None   # 周转率同比变化(%)
    multiplier_change_pct: Optional[float] = None # 杠杆变化(%)
    
    # 信号判定
    signal: DuPontSignal = DuPontSignal.LOW_QUALITY
    signal_description: str = "No analysis performed"
    
    # 动态估值指标（结合市值）
    dynamic_pe: Optional[float] = None             # 动态市盈率(TTM)
    dynamic_pb: Optional[float] = None             # 动态市净率
    dynamic_roe: Optional[float] = None            # 动态ROE
    
    # 质量评分 [0, 100]
    quality_score: float = 0.0
    
    # 风险提示列表
    warnings: List[str] = field(default_factory=list)


class DuPontAnalyzer:
    """
    杜邦分析智能拆解器
    
    核心功能：
    1. 从财务报表JSON自动提取三因子所需字段
    2. 计算标准杜邦分解（5步法或3步法）
    3. TTM滚动计算与动态估值联动
    4. 多期对比与趋势分析
    5. 自动生成投资信号与质量评级
    """
    
    def __init__(
        self,
        min_data_points: int = 4,              # 最少需要几个季度的数据
        quality_thresholds: Dict[str, float] = None,
    ):
        """
        初始化分析器
        
        :param min_data_points: 进行有效分析的最少历史报告数
        :param quality_thresholds: 各因子的质量阈值
        """
        self.min_data_points = min_data_points
        
        self.quality_thresholds = quality_thresholds or {
            "high_margin": 15.0,          # 高净利率阈值(>%)
            "high_turnover": 0.8,         # 高周转率阈值(次)
            "low_leverage": 1.5,          # 低杠杆阈值(<倍)
            "warning_roe_drop": -5.0,    # ROE下降预警幅度(%)
            "anomaly_change": 50.0,      # 异常变动阈值(%)
        }
    
    def calculate_dupont_factors(
        self,
        financial_data: Dict[str, Any],
        report_date: date,
    ) -> DuPontFactors:
        """
        从财务报表数据计算杜邦三因子
        
        输入数据要求（来自东方财富API的FinancialReport格式）：
        {
            "total_revenue": 营业总收入(亿元),
            "net_profit": 净利润(亿元),
            "total_assets": 总资产(亿元),
            "equity": 股东权益(亿元),
            ...
        }
        
        公式实现：
        1. Net_Profit_Margin = Net_Profit / Total_Revenue
        2. Asset_Turnover = Total_Revenue / Total_Assets
        3. Equity_Multiplier = Total_Assets / Equity
        4. ROE = Margin × Turnover × Multiplier
        
        :param financial_data: 财务数据字典
        :param report_date: 报告期截止日
        :return: DuPontFactors对象
        """
        # 提取关键字段（带默认值处理）
        revenue = financial_data.get('total_revenue', 0) or 0
        profit = financial_data.get('net_profit', 0) or 0
        assets = financial_data.get('total_assets', 0) or 0
        equity = financial_data.get('equity', 0) or 0
        
        # 数据有效性检查
        if revenue <= 0 or assets <= 0 or equity <= 0:
            return DuPontFactors(
                net_profit_margin=0.0,
                asset_turnover=0.0,
                equity_multiplier=0.0,
                roe=0.0,
                report_date=report_date,
                data_source="invalid_data",
            )
        
        # ====== 三因子计算 ======
        # 1. 净利率 (%) - 盈利能力
        net_profit_margin = (profit / revenue) * 100
        
        # 2. 资产周转率 (次/年) - 运营效率
        # 注意：如果输入是单季度数据，需年化处理
        asset_turnover = revenue / assets
        
        # 3. 权益乘数 (倍) - 财务杠杆
        equity_multiplier = assets / equity
        
        # 4. ROE (%) - 综合结果
        roe = net_profit_margin * asset_turnover * equity_multiplier / 100
        # （因为margin已经是百分比形式，这里需要除以100还原）
        
        # 更精确的计算方式（避免精度损失）
        # ROE = Profit / Equity
        roe_direct = (profit / equity) * 100 if equity > 0 else 0.0
        roe = roe_direct  # 使用直接计算的结果更准确
        
        return DuPontFactors(
            net_profit_margin=round(net_profit_margin, 4),
            asset_turnover=round(asset_turnover, 4),
            equity_multiplier=round(equity_multiplier, 4),
            roe=round(roe, 4),
            report_date=report_date,
            data_source="eastmoney_fundamental",
        )
    
    def calculate_ttm_factors(
        self,
        quarterly_reports: List[Dict[str, Any]],
    ) -> DuPontFactors:
        """
        计算TTM（滚动十二个月）版本的杜邦因子
        
        TTM原理：
        将最近4个季度的财务数据累加，
        模拟"过去12个月"的经营成果。
        
        适用场景：
        - 消除季节性波动影响
        - 与当前股价/市值进行动态估值
        - 跨公司横向对比时保持时间一致性
        
        算法：
        1. 收集最近4个季度的报告（Q1→Q2→Q3→Q4 或 Q2→Q3→Q4→次年Q1等）
        2. 对Revenue、Profit进行累加
        3. Assets、Equity取最新一期的值（时点数据不累加）
        4. 使用累加后的数据重新计算三因子
        
        :param quarterly_reports: 季度财报列表（按时间升序排列）
        :return: TTM版本的DuPontFactors
        """
        if len(quarterly_reports) < 4:
            raise ValueError(f"TTM计算至少需要4个季度数据，当前仅{len(quarterly_reports)}个")
        
        # 取最近4个季度
        recent_quarters = quarterly_reports[-4:]
        latest_report_date = recent_quarters[-1].get('report_date') or recent_quarterly[-1].get('publish_date')
        
        # 累加流量指标（利润表项目）
        ttm_revenue = sum(
            q.get('total_revenue', 0) or 0 
            for q in recent_quarters
        )
        ttm_profit = sum(
            q.get('net_profit', 0) or 0 
            for q in recent_quarters
        )
        
        # 取存量指标的最新值（资产负债表项目）
        latest_assets = (
            recent_quarters[-1].get('total_assets') or 
            recent_quarters[-2].get('total_assets') or 0
        )
        latest_equity = (
            recent_quarters[-1].get('equity') or 
            recent_quarters[-2].get('equity') or 0
        )
        
        # 构造TTM财务数据字典并调用标准计算函数
        ttm_financial_data = {
            'total_revenue': ttm_revenue,
            'net_profit': ttm_profit,
            'total_assets': latest_assets,
            'equity': latest_equity,
        }
        
        report_date = datetime.strptime(
            str(latest_report_date), "%Y-%m-%d"
        ).date() if isinstance(latest_report_date, str) else date.today()
        
        factors = self.calculate_dupont_factors(ttm_financial_data, report_date)
        
        # 标记为TTM版本
        factors.data_source = "ttm_calculated"
        
        return factors
    
    def classify_signal(
        self,
        current: DuPontFactors,
        previous: Optional[DuPontFactors] = None,
    ) -> Tuple[DuPontSignal, str]:
        """
        基于杜邦因子分类企业类型与信号
        
        判定规则矩阵：
        | 净利率 | 周转率 | 权益乘数 | 类型标签         |
        |--------|--------|---------|-----------------|
        | 高(>15%)| 高(>0.8)| 低(<1.5)| HIGH_QUALITY    |
        | 高     | 低     | -       | PROFIT_DRIVEN   |
        | 低     | 高     | -       | EFFICIENCY_DRIVEN|
        | -      | -      | 高(>2.5)| LEVERAGE_DRIVEN |
        | 低(<5%)| 低(<0.3)| -       | LOW_QUALITY     |
        
        :param current: 当前期因子
        :param previous: 上期因子（可选，用于趋势判断）
        :return: (signal_type, description)
        """
        thresholds = self.quality_thresholds
        margin = current.net_profit_margin
        turnover = current.asset_turnover
        multiplier = current.equity_multiplier
        
        signals = []
        description_parts = []
        
        # 维度1：盈利能力评估
        if margin >= thresholds['high_margin']:
            signals.append("profit")
            description_parts.append(f"净利率优秀({margin:.1f}%)")
        elif margin < 5:
            signals.append("weak_profit")
            description_parts.append(f"净利率偏低({margin:.1f}%)")
        
        # 维度2：运营效率评估
        if turnover >= thresholds['high_turnover']:
            signals.append("efficiency")
            description_parts.append(f"周转率高({turnover:.2f}次)")
        elif turnover < 0.3:
            signals.append("inefficient")
            description_parts.append(f"周转率低({turnover:.2f}次)")
        
        # 维度3：风险评估
        if multiplier <= thresholds['low_leverage']:
            signals.append("conservative")
            description_parts.append(f"杠杆稳健({multiplier:.2f}倍)")
        elif multiplier >= 2.5:
            signals.append("high_leverage")
            description_parts.append(f"杠杆较高({multiplier:.2f}倍)")
        
        # 趋势判断（如果有历史数据）
        is_improving = False
        is_declining = False
        
        if previous and previous.roe != 0:
            roe_change = current.roe - previous.roe
            
            if roe_change > thresholds['warning_roe_drop'] * -1:
                is_improving = True
                description_parts.append(f"ROE改善(+{roe_change:.2f}%)")
            elif roe_change < thresholds['warning_roe_drop']:
                is_declining = True
                description_parts.append(f"ROE恶化({roe_change:.2f}%)")
            
            # 单因子变动检测
            margin_change = margin - previous.net_profit_margin
            turnover_change = turnover - previous.asset_turnover
            
            if abs(margin_change) > thresholds['anomaly_change']:
                description_parts.append(
                    f"净利率异常波动({margin_change:+.1f}%)"
                )
            
            if abs(turnover_change) > thresholds['anomaly_change'] * 0.5:
                description_parts.append(
                    f"周转率异常变动({turnover_change:+.2f})"
                )
        
        # 最终分类逻辑
        if ("profit" in signals or "efficiency" in signals) and "conservative" in signals:
            signal = DuPontSignal.HIGH_QUALITY
            desc = f"高质量企业：{'、'.join(description_parts)}"
            
        elif "profit" in signals:
            signal = DuPontSignal.PROFIT_DRIVEN
            desc = f"利润驱动型：{'、'.join(description_parts)}"
            
        elif "efficiency" in signals:
            signal = DuPontSignal.EFFICIENCY_DRIVEN
            desc = f"效率驱动型：{'、'.join(description_parts)}"
            
        elif "high_leverage" in signals:
            signal = DuPontSignal.LEVERAGE_DRIVEN
            desc = f"杠杆驱动型：{'、'.join(description_parts)}"
            
        elif "weak_profit" in signals or "inefficient" in signals:
            if is_declining:
                signal = DuPontSignal.DETERIORATING
                desc = f"质量恶化中：{'、'.join(description_parts)}"
            else:
                signal = DuPontSignal.LOW_QUALITY
                desc = f"低质量企业：{'、'.join(description_parts)}"
        else:
            signal = DuPontSignal.LOW_QUALITY
            desc = f"待观察：{'、'.join(description_parts)}"
        
        return (signal, desc)
    
    def calculate_quality_score(
        self,
        factors: DuPontFactors,
    ) -> float:
        """
        计算综合质量评分 [0, 100]
        
        评分维度（加权平均）：
        - 盈利能力（40%）：净利率越高分越高
        - 运营效率（30%）：周转率越高分越高  
        - 财务健康（30%）：杠杆适中得分最高（过高过低都扣分）
        
        :param factors: 杜邦因子对象
        :return: 0-100的质量分数
        """
        score_components = {}
        
        # 1. 盈利能力评分 [0, 40]
        margin = factors.net_profit_margin
        if margin >= 20:
            profit_score = 40.0
        elif margin >= 10:
            profit_score = 30.0 + (margin - 10) * 1.0
        elif margin >= 0:
            profit_score = margin * 3.0
        else:
            profit_score = max(0, 20.0 + margin * 2.0)  # 允许小幅亏损但扣分
        score_components['profit'] = profit_score
        
        # 2. 运营效率评分 [0, 30]
        turnover = factors.asset_turnover
        if turnover >= 1.5:
            efficiency_score = 30.0
        elif turnover >= 0.8:
            efficiency_score = 20.0 + (turnover - 0.8) * 25.0
        elif turnover >= 0.3:
            efficiency_score = 5.0 + (turnover - 0.3) * 50.0
        else:
            efficiency_score = turnover * 16.67  # 极低周转
        score_components['efficiency'] = efficiency_score
        
        # 3. 财务健康评分 [0, 30]
        multiplier = factors.equity_multiplier
        ideal_multiplier = 1.5  # 最优杠杆区间中心
        deviation = abs(multiplier - ideal_multiplier)
        
        if deviation <= 0.3:
            leverage_score = 30.0  # 接近最优
        elif deviation <= 1.0:
            leverage_score = 25.0 - (deviation - 0.3) * 7.14
        elif multiplier > 3.0:
            leverage_score = max(0, 15.0 - (multiplier - 3.0) * 5)  # 过高风险
        elif multiplier < 1.0:
            leverage_score = multiplier * 20.0  # 过于保守未充分利用杠杆
        else:
            leverage_score = max(0, 20.0 - deviation * 5)
        score_components['leverage'] = leverage_score
        
        # 加权汇总
        total_score = sum(score_components.values())
        
        return round(min(100.0, max(0.0, total_score)), 2)
    
    async def full_analysis(
        self,
        stock_code: str,
        company_name: str,
        current_report: Dict[str, Any],
        historical_reports: Optional[List[Dict[str, Any]]] = None,
        market_cap: Optional[float] = None,
        current_price: Optional[float] = None,
    ) -> DuPontAnalysisResult:
        """
        执行完整的杜邦分析流程
        
        完整步骤：
        1. 解析当期财报 → 计算三因子
        2. 解析历史财报 → 计算同比变动
        3. 如有足够季度数据 → 计算TTM版本
        4. 结合市值 → 计算动态PE/PB/ROE
        5. 生成质量评分与信号判定
        6. 生成风险提示列表
        
        :param stock_code: 股票代码
        :param company_name: 公司名称
        :param current_report: 最新一期财报数据
        :param historical_reports: 历史财报列表（用于对比）
        :param market_cap: 当前总市值(亿元)，用于动态估值
        :param current_price: 当前股价(元)，用于计算EPS/BPS
        :return: 完整的分析结果
        """
        warnings_list = []
        
        # Step 1: 当期杜邦因子
        report_date_str = current_report.get('report_date') or current_report.get('publish_date')
        report_date = (
            datetime.strptime(report_date_str, "%Y%m%d").date()
            if isinstance(report_date_str, str) and len(report_date_str) == 8
            else date.today()
        )
        
        current_factors = self.calculate_dupont_factors(current_report, report_date)
        
        # Step 2: 历史对比（如有数据）
        previous_factors = None
        margin_change = None
        turnover_change = None
        multiplier_change = None
        
        if historical_reports and len(historical_reports) >= 1:
            prev_report = historical_reports[-1]
            prev_date_str = prev_report.get('report_date')
            prev_date = (
                datetime.strptime(prev_date_str, "%Y%m%d").date()
                if isinstance(prev_date_str, str) and len(prev_date_str) == 8
                else report_date
            )
            
            previous_factors = self.calculate_dupont_factors(prev_report, prev_date)
            
            # 计算同比变动
            if previous_factors.net_profit_margin != 0:
                margin_change = (
                    (current_factors.net_profit_margin - previous_factors.net_profit_margin)
                    / abs(previous_factors.net_profit_margin) * 100
                )
            
            if previous_factors.asset_turnover != 0:
                turnover_change = (
                    (current_factors.asset_turnover - previous_factors.asset_turnover)
                    / previous_factors.asset_turnover * 100
                )
            
            if previous_factors.equity_multiplier != 0:
                multiplier_change = (
                    (current_factors.equity_multiplier - previous_factors.equity_multiplier)
                    / previous_factors.equity_multiplier * 100
                )
        
        # Step 3: TTM计算（如季度数据充足）
        ttm_factors = None
        if historical_reports and len(historical_reports) >= 3:
            try:
                all_reports = historical_reports + [current_report]
                ttm_factors = self.calculate_ttm_factors(all_reports)
            except ValueError as e:
                warnings_list.append(f"TTM计算失败: {str(e)}")
        
        # Step 4: 动态估值（如提供市值数据）
        dynamic_pe = None
        dynamic_pb = None
        dynamic_roe = None
        
        if market_cap and current_price and current_factors.roe != 0:
            # 动态PE = 市值 / TTM净利润
            ttm_profit = (
                ttm_factors.net_profit_margin * 
                (ttm_factors.asset_turnover * (ttm_factors.total_assets or market_cap)) / 100
                if ttm_factors else current_report.get('net_profit', 0)
            )
            
            if ttm_profit and ttm_profit > 0:
                dynamic_pe = market_cap / ttm_profit
                warnings_list.append(f"动态PE(TTM): {dynamic_pe:.1f}")
            
            # 动态PB = 市值 / 股东权益
            equity_value = (
                ttm_factors.equity_multiplier and 
                (market_cap / ttm_factors.equity_multiplier if ttm_factors.equity_multiplier > 0 else None)
                or current_report.get('equity', 0)
            )
            
            if equity_value and equity_value > 0:
                dynamic_pb = market_cap / equity_value
                warnings_list.append(f"动态PB: {dynamic_pb:.2f}")
            
            # 动态ROE = TTM净利润 / 股东权益
            if ttm_factors:
                dynamic_roe = ttm_factors.roe
            else:
                dynamic_roe = current_factors.roe
        
        # Step 5: 信号判定与质量评分
        signal, signal_desc = self.classify_signal(current_factors, previous_factors)
        quality_score = self.calculate_quality_score(current_factors)
        
        # Step 6: 风险提示生成
        if current_factors.equity_multiplier > 3.0:
            warnings_list.append("杠杆率过高，财务风险较大")
        
        if current_factors.net_profit_margin < 0:
            warnings_list.append("企业处于亏损状态")
        
        if margin_change and margin_change < -30:
            warnings_list.append(f"净利率大幅下滑{abs(margin_change):.1f}%")
        
        if previous_factors and current_factors.roe < previous_factors.roe * 0.7:
            warnings_list.append("ROE显著恶化，需关注经营状况")
        
        # 组装最终结果
        result = DuPontAnalysisResult(
            stock_code=stock_code,
            company_name=company_name,
            current_factors=current_factors,
            previous_factors=previous_factors,
            ttm_factors=ttm_factors,
            margin_change_pct=round(margin_change, 2) if margin_change else None,
            turnover_change_pct=round(turnover_change, 2) if turnover_change else None,
            multiplier_change_pct=round(multiplier_change, 2) if multiplier_change else None,
            signal=signal,
            signal_description=signal_desc,
            dynamic_pe=round(dynamic_pe, 2) if dynamic_pe else None,
            dynamic_pb=round(dynamic_pb, 2) if dynamic_pb else None,
            dynamic_roe=round(dynamic_roe, 2) if dynamic_roe else None,
            quality_score=quality_score,
            warnings=warnings_list,
        )
        
        return result


# 便捷函数：API接口输出
async def get_dupont_analysis(
    stock_code: str,
    company_name: str,
    current_report: Dict[str, Any],
    historical_reports: List[Dict[str, Any]] = None,
    market_cap: float = None,
    current_price: float = None,
) -> Dict[str, Any]:
    """
    获取杜邦分析的API友好格式输出
    """
    analyzer = DuPontAnalyzer()
    result = await analyzer.full_analysis(
        stock_code=stock_code,
        company_name=company_name,
        current_report=current_report,
        historical_reports=historical_reports,
        market_cap=market_cap,
        current_price=current_price,
    )
    
    output = {
        "stock_code": result.stock_code,
        "company_name": result.company_name,
        "analysis_timestamp": datetime.utcnow().isoformat(),
        
        "dupont_decomposition": {
            "current_period": result.current_factors.to_dict(),
            "previous_period": result.previous_factors.to_dict() if result.previous_factors else None,
            "ttm_version": result.ttm_factors.to_dict() if result.ttm_factors else None,
        },
        
        "changes_yoy": {
            "net_profit_margin_pct": result.margin_change_pct,
            "asset_turnover_pct": result.turnover_change_pct,
            "equity_multiplier_pct": result.multiplier_change_pct,
        },
        
        "dynamic_valuation": {
            "pe_ttm": result.dynamic_pe,
            "pb_dynamic": result.dynamic_pb,
            "roe_dynamic": result.dynamic_roe,
        },
        
        "quality_assessment": {
            "score": result.quality_score,
            "grade": _score_to_grade(result.quality_score),
            "signal": result.signal.value,
            "interpretation": result.signal_description,
        },
        
        "risk_warnings": result.warnings,
    }
    
    return output


def _score_to_grade(score: float) -> str:
    """将数值分数转换为等级"""
    if score >= 85:
        return "A (优秀)"
    elif score >= 70:
        return "B (良好)"
    elif score >= 55:
        return "C (一般)"
    elif score >= 40:
        return "D (较差)"
    else:
        return "F (危险)"


__all__ = [
    'DuPontAnalyzer',
    'DuPontFactors',
    'DuPontAnalysisResult',
    'get_dupont_analysis',
]
