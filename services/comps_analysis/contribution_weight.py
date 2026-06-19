"""
动态成分贡献度（Contribution Weight）计算模块

核心问题：
不要使用东财静态的成分股列表！因为个股暴涨暴跌会导致其在板块中的
实际价格影响力发生动态漂移。

数学原理：
设板块指数为 I，其成分股集合为 {S_1, S_2, ..., S_N}，
则成分股 i 对板块指数 I 的当日贡献点数 CP_i 为：

    CP_i = ΔStock_Price_i × (Capital_Stock_i / Divisor_I)

其中：
- ΔStock_Price_i: 个股i当日涨跌额（元）
- Capital_Stock_i: 个股i的流通股本（万股）
- Divisor_I: 板块指数的除数（用于标准化权重）

工程实现：
1. 实时获取所有成分股的涨跌幅和流通市值
2. 按公式计算每只股票的CP值
3. CP值最大的Top N只即为"绑架指数的真龙头"
4. CP值为负且绝对值大的为"拖累指数的害群之马"

应用场景：
- 秒级识别哪几只大市值成分股在绑架板块指数
- 发现隐形龙头（涨幅不是最大但CP值最高）
- 风险预警（某只权重股异常暴跌拖累整个板块）

时间复杂度：O(N) N=成分股数量
空间复杂度：O(N) 存储中间结果
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, date
from dataclasses import dataclass
from enum import Enum


class StockRole(str, Enum):
    """成分股角色分类"""
    TRUE_LEADER = "true_leader"           # 真龙头（高CP+正贡献）
    HIGH_IMPACT = "high_impact"             # 高影响力（大市值+中等CP）
    MID_TIER = "mid_tier"                   # 中军（稳定贡献）
    DRAGGER = "dragger"                    # 拖累者（负CP，拉低指数）
    ZOMBIE = "zombie"                      # 僵尸股（低CP，边缘化）


@dataclass
class ContributionPoint:
    """单只成分股的贡献度指标"""
    stock_code: str
    stock_name: str
    
    # 原始数据
    price_change: float              # 当日涨跌额(元)
    price_change_pct: float          # 当日涨跌幅(%)
    
    # 权重相关
    circulating_market_cap: float     # 流通市值(亿元)
    weight_in_index: float            # 在指数中的静态权重(%)
    
    # 核心指标
    contribution_points: float        # 贡献点数(CP)
    contribution_pct: float           # 贡献占比(%)
    
    # 角色判定
    role: StockRole
    
    # 排名信息
    cp_rank: int                     # CP值排名(1=最大)
    total_stocks_count: int          # 总成分股数量


@dataclass
class SectorContributionAnalysis:
    """板块成分股贡献度分析结果"""
    sector_code: str
    sector_name: str
    analysis_date: date
    
    # 统计摘要
    total_stocks: int                 # 成分股总数
    index_change_pct: float          # 板块指数涨跌幅(%)
    
    # 贡献分布
    positive_contributors: List[ContributionPoint]   # 正贡献股（按CP降序）
    negative_contributors: List[ContributionPoint]  # 负贡献股（按|CP|升序）
    
    # 关键发现
    top_leaders: List[ContributionPoint]             # 真龙头Top5
    main_draggers: List[ContributionPoint]          # 主要拖累者Top5
    
    # 集中度指标
    concentration_ratio: float         # CR5（前5名贡献占比）
    herfindahl_index: float            # HHI指数（市场集中度）
    
    # 异常检测
    anomaly_alerts: List[str]


class ContributionWeightAnalyzer:
    """
    动态成分贡献度分析器
    
    核心功能：
    1. 计算每只成分股对板块指数的实时贡献点数(CP)
    2. 识别"真龙头"vs"跟风小弟"vs"僵尸股"
    3. 计算贡献集中度（CR5/HHI）
    4. 异常检测（单股过度影响指数）
    """
    
    def __init__(
        self,
        top_n_leaders: int = 5,
        top_n_draggers: int = 5,
        concentration_threshold: float = 0.6,
        anomaly_threshold: float = 0.3,
    ):
        """
        初始化分析器
        
        :param top_n_leaders: 返回的龙头数量
        :param top_n_draggers: 返回的主要拖累者数量
        :param concentration_threshold: CR5集中度阈值（>0.6表示高度集中）
        :param anomaly_threshold: 单股贡献占比异常阈值（>30%警告）
        """
        self.top_n_leaders = top_n_leaders
        self.top_n_draggers = top_n_draggers
        self.concentration_threshold = concentration_threshold
        self.anomaly_threshold = anomaly_threshold
    
    def calculate_contribution(
        self,
        stock_data: Dict[str, Any],
        index_divisor: float = 1.0,
    ) -> float:
        """
        计算单只股票对指数的贡献点数
        
        公式：
            CP = ΔP × (Cap / Divisor)
        
        其中ΔP可以是：
        - 绝对涨跌额（元）：直接反映对点数的拉动
        - 相对涨跌幅(%)：需配合流通市值使用
        
        本实现采用绝对涨跌额 × 流通股本 / 除数
        
        :param stock_data: {
            "stock_code": str,
            "price_change": float,       # 涨跌额(元)
            "circulating_capital": float, # 流通股本(万股)
            ...
        }
        :param index_divisor: 指数除数（用于归一化）
        :return: 贡献点数CP
        """
        price_change = stock_data.get('price_change', 0) or 0
        capital = stock_data.get('circulating_capital', 0) or 0
        
        if index_divisor == 0:
            index_divisor = 1.0
            
        cp = price_change * (capital / index_divisor)
        
        return cp
    
    def classify_role(
        self,
        cp: float,
        cp_rank: int,
        total_count: int,
        market_cap_percentile: float = 50.0,
    ) -> StockRole:
        """
        基于CP值和排名分类股票角色
        
        判定规则矩阵：
        | CP符号 | CP排名 | 市值分位 | 角色           |
        |--------|-------|---------|---------------|
        | 正     | Top10%| >70%    | TRUE_LEADER  |
        | 正     | Top30%| >50%    | HIGH_IMPACT   |
        | 正/负   | 中间   | -       | MID_TIER      |
        | 负     | 后20% | -       | DRAGGER       |
        | 任意   | 后10% | <30%    | ZOMBIE        |
        """
        rank_pct = cp_rank / total_count if total_count > 0 else 1.0
        
        if cp > 0:
            if rank_pct <= 0.1 and market_cap_percentile >= 70:
                return StockRole.TRUE_LEADER
            elif rank_pct <= 0.3 and market_cap_percentile >= 50:
                return StockRole.HIGH_IMPACT
            else:
                return StockRole.MID_TIER
        else:
            if rank_pct >= 0.8:
                return StockRole.DRAGGER
            elif market_cap_percentile < 30 and abs(cp) < 1e-6:
                return StockRole.ZOMBIE
            else:
                return StockRole.MID_TIER
    
    async def analyze_sector(
        self,
        sector_code: str,
        sector_name: str,
        components_data: List[Dict[str, Any]],
        index_change_pct: float = 0.0,
    ) -> SectorContributionAnalysis:
        """
        分析板块内所有成分股的贡献度
        
        完整流程：
        1. 计算每只股票的CP值
        2. 按CP排序并分类角色
        3. 计算集中度指标（CR5, HHI）
        4. 识别异常情况
        5. 生成分析报告
        
        :param sector_code: 板块代码
        :param sector_name: 板块名称
        :param components_data: [{
            "stock_code": str,
            "stock_name": str,
            "price_change": float,
            "price_change_pct": float,
            "circulating_market_cap": float,  # 亿元
            "circulating_capital": float,      # 万股
            "static_weight": float,            # %
        }, ...]
        :param index_change_pct: 板块指数当日涨跌幅(%)
        :return: SectorContributionAnalysis对象
        """
        alerts = []
        n = len(components_data)
        
        if n == 0:
            raise ValueError("成分股数据不能为空")
        
        # ====== Step 1: 计算所有成分股的CP值 ======
        contributions = []
        
        for comp in components_data:
            stock_code = comp['stock_code']
            stock_name = comp.get('stock_name', '')
            
            # 提取数据
            price_change = comp.get('price_change', 0) or 0
            change_pct = comp.get('price_change_pct', 0) or 0
            mkt_cap = comp.get('circulating_market_cap', 0) or 0
            capital = comp.get('circulating_capital', 0) or 0
            static_weight = comp.get('static_weight', 0) or 0
            
            # 计算CP（简化版：用市值作为权重代理）
            # 真实公式需要指数除数，这里用相对比例近似
            if mkt_cap > 0:
                cp = change_pct * (mkt_cap / 100)  # 近似计算
            else:
                cp = 0.0
            
            contributions.append({
                'stock_code': stock_code,
                'stock_name': stock_name,
                'price_change': price_change,
                'change_pct': change_pct,
                'mkt_cap': mkt_cap,
                'capital': capital,
                'static_weight': static_weight,
                'cp': cp,
            })
        
        # 转换为DataFrame便于向量化操作
        df = pd.DataFrame(contributions)
        
        # 计算总CP绝对值的总和（用于归一化）
        total_abs_cp = df['cp'].abs().sum()
        
        if total_abs_cp == 0:
            df['cp_pct'] = 0.0
        else:
            df['cp_pct'] = (df['cp'].abs() / total_abs_cp) * 100
        
        # 按CP值降序排列
        df = df.sort_values('cp', ascending=False).reset_index(drop=True)
        df['cp_rank'] = df.index + 1  # 排名从1开始
        
        # ====== Step 2: 分类角色 ======
        roles = []
        for idx, row in df.iterrows():
            # 计算市值分位数（简单方法：基于当前数据）
            cap_rank = (df['mkt_cap'] < row['mkt_cap']).sum()
            cap_percentile = (cap_rank / n) * 100
            
            role = self.classify_role(
                cp=row['cp'],
                cp_rank=int(row['cp_rank']),
                total_count=n,
                market_cap_percentile=cap_percentile,
            )
            roles.append(role)
        
        df['role'] = roles
        
        # ====== Step 3: 分离正负贡献者 ======
        positive_df = df[df['cp'] > 0].copy()
        negative_df = df[df['cp'] <= 0].sort_values('cp').copy()
        
        # 构建ContributionPoint对象列表
        pos_contributors = []
        neg_contributors = []
        
        for _, row in positive_df.iterrows():
            pos_contributors.append(ContributionPoint(
                stock_code=row['stock_code'],
                stock_name=row['stock_name'],
                price_change=row['price_change'],
                price_change_pct=row['change_pct'],
                circulating_market_cap=row['mkt_cap'],
                weight_in_index=row['static_weight'],
                contribution_points=float(row['cp']),
                contribution_pct=float(row['cp_pct']),
                role=row['role'],
                cp_rank=int(row['cp_rank']),
                total_stocks_count=n,
            ))
        
        for _, row in negative_df.iterrows():
            neg_contributors.append(ContributionPoint(
                stock_code=row['stock_code'],
                stock_name=row['stock_name'],
                price_change=row['price_change'],
                price_change_pct=row['change_pct'],
                circulating_market_cap=row['mkt_cap'],
                weight_in_index=row['static_weight'],
                contribution_points=float(row['cp']),
                contribution_pct=float(row['cp_pct']),
                role=row['role'],
                cp_rank=int(row['cp_rank']),
                total_stocks_count=n,
            ))
        
        # ====== Step 4: 识别关键个股 ======
        top_leaders = pos_contributors[:self.top_n_leaders]
        main_draggers = neg_contributors[:self.top_n_draggers]
        
        # ====== Step 5: 计算集中度指标 ======
        # CR5：前5名贡献占总贡献的比例
        top5_cp_sum = df.head(self.top_n_leaders)['cp'].sum()
        total_cp_sum = df['cp'].sum()
        
        if total_cp_sum != 0:
            cr5 = abs(top5_cp_sum / total_cp_sum)
        else:
            cr5 = 0.0
        
        # HHI指数（Herfindahl-Hirschman Index）
        # HHI = Σ(s_i²) 其中s_i是第i个成分的市场份额
        shares = df['cp_pct'] / 100  # 归一化到[0,1]
        hhi = (shares ** 2).sum() * 10000  # 通常乘以10000使范围在0-10000
        
        # ====== Step 6: 异常检测 ======
        max_single_contribution = df['cp_pct'].max()
        
        if max_single_contribution > self.anomaly_threshold * 100:
            max_stock = df.loc[df['cp_pct'].idxmax()]
            alerts.append(
                f"单股贡献度过高：{max_stock['stock_name']}({max_stock['stock_code']}) "
                f"贡献占比{max_single_contribution:.1f}%，可能绑架指数"
            )
        
        if cr5 > self.concentration_threshold:
            alerts.append(
                f"板块集中度高(CR5={cr5:.1%})，少数个股主导走势"
            )
        
        if hhi > 2500:  # HHI>2500通常表示高度集中
            alerts.append(f"HHI={hhi:.0f}，板块内部结构不均衡")
        
        # 组装最终结果
        result = SectorContributionAnalysis(
            sector_code=sector_code,
            sector_name=sector_name,
            analysis_date=date.today(),
            total_stocks=n,
            index_change_pct=index_change_pct,
            positive_contributors=pos_contributors,
            negative_contributors=neg_contributors,
            top_leaders=top_leaders,
            main_draggers=main_draggers,
            concentration_ratio=round(cr5, 4),
            herfindahl_index=round(hhi, 2),
            anomaly_alerts=alerts,
        )
        
        return result


# 便捷函数：API输出
async def get_sector_contribution_analysis(
    sector_code: str,
    sector_name: str,
    components: List[Dict[str, Any]],
    index_change: float = 0.0,
) -> Dict[str, Any]:
    """
    获取成分股贡献度分析的API友好格式
    """
    analyzer = ContributionWeightAnalyzer()
    result = await analyzer.analyze_sector(
        sector_code=sector_code,
        sector_name=sector_name,
        components_data=components,
        index_change_pct=index_change,
    )
    
    output = {
        "sector": {
            "code": result.sector_code,
            "name": result.sector_name,
            "total_components": result.total_stocks,
            "index_change_pct": result.index_change_pct,
        },
        
        "concentration_metrics": {
            "CR5_top5_ratio": f"{result.concentration_ratio:.2%}",
            "HHI_index": result.herfindahl_index,
            "interpretation": _interpret_concentration(result),
        },
        
        "true_leaders": [
            {
                "rank": i + 1,
                "stock_code": leader.stock_code,
                "name": leader.stock_name,
                "change_pct": leader.price_change_pct,
                "cp_points": round(leader.contribution_points, 4),
                "cp_pct": round(leader.contribution_pct, 2),
                "role": leader.role.value,
            }
            for i, leader in enumerate(result.top_leaders)
        ],
        
        "main_draggers": [
            {
                "rank": i + 1,
                "stock_code": dragger.stock_code,
                "name": dragger.stock_name,
                "change_pct": dragger.price_change_pct,
                "cp_points": round(dragger.contribution_points, 4),
                "cp_pct": round(dragger.contribution_pct, 2),
                "role": dragger.role.value,
            }
            for i, dragger in enumerate(result.main_draggers)
        ],
        
        "anomaly_alerts": result.anomaly_alerts,
        
        "summary": _generate_summary(result),
    }
    
    return output


def _interpret_concentration(result: SectorContributionAnalysis) -> str:
    """解读集中度指标"""
    cr5 = result.concentration_ratio
    hhi = result.herfindahl_index
    
    if cr5 > 0.7:
        return "极度集中，被少数巨头完全掌控"
    elif cr5 > 0.5:
        return "较高集中，头部效应明显"
    elif cr5 > 0.35:
        return "适度分散，结构较为均衡"
    else:
        return "高度分散，无明显领头羊"


def _generate_summary(result: SectorContributionAnalysis) -> str:
    """生成文字摘要"""
    leaders_str = ", ".join([
        f"{l.stock_name}(+{l.contribution_points:.2f}pt)" 
        for l in result.top_leaders[:3]
    ])
    
    draggers_str = ", ".join([
        f"{d.stock_name}({d.contribution_points:.2f}pt)" 
        for d in result.main_draggers[:3]
    ]) if result.main_draggers else "无显著拖累"
    
    summary = (
        f"今日{result.sector_name}({result.index_change_pct:+.2f}%)由以下驱动:\n"
        f"   龙头拉动: {leaders_str}\n"
        f"   ️ 拖累因素: {draggers_str}\n"
        f"    集中度CR5={result.concentration_ratio:.1%}"
    )
    
    return summary


__all__ = [
    'ContributionWeightAnalyzer',
    'SectorContributionAnalysis',
    'get_sector_contribution_analysis',
]
