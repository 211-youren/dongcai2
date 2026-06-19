"""
Beta系数与相关系数（Beta & Correlation）分析模块

数学原理：

1. Beta系数（贝塔系数）：
   衡量个股相对于其所属板块指数的波动敏感度
   
   公式：β_i = Cov(R_i, R_S) / Var(R_S)
   
   其中：
   - R_i: 个股i的收益率序列
   - R_S: 板块指数S的收益率序列
   - Cov(): 协方差
   - Var(): 方差

2. 皮尔逊相关系数(Pearson Correlation)：
   衡量线性相关程度，取值范围[-1, 1]
   
   公式：r = Cov(R_i, R_S) / (σ_i × σ_S)

分类标签画像（基于金融工程实践）：

 条件           β范围     r范围     标签                 

 β > 1.2        高弹性   r > 0.8  板块高弹性先锋(真龙头)
 0.8 < β < 1.2 正常     r > 0.8  板块中枢基石(权重中军)
 β < 0.5        低弹性   r < 0.3  边缘成分股(僵尸股)   
 β < 0          负相关   -        对冲属性(防御型)     


工程优化：
- 使用NumPy向量化计算协方差矩阵，时间复杂度O(N×K)
- 支持滚动窗口计算动态Beta（捕捉β的变化趋势）
- 自动处理缺失值（停牌期间的数据）
- 统计显著性检验（t检验）

应用场景：
1. 组合构建：选择高β股票进攻，低β股票防守
2. 风险管理：监控组合整体β暴露
3. 异常检测：β突然逆势拉升可能预示主力操作
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, date, timedelta
from dataclasses import dataclass
from enum import Enum
from scipy import stats as scipy_stats


class StockCategory(str, Enum):
    """基于Beta和Correlation的股票分类"""
    HIGH_BETA_LEADER = "high_beta_leader"           # 高弹性先锋（真龙头）
    CORE_HOLDING = "core_holding"                   # 中枢基石（权重中军）
    DEFENSIVE_HEDGE = "defensive_hedge"             # 防御对冲（负β）
    ZOMBIE_STOCK = "zombie_stock"                   # 僵尸边缘（低相关性）
    UNCORRELATED = "uncorrelated"                    # 无关独立（低r）


@dataclass
class BetaCorrelationResult:
    """单只股票的Beta和相关系数"""
    stock_code: str
    stock_name: str
    
    # 核心指标
    beta: float                           # Beta系数
    correlation: float                   # 皮尔逊相关系数r
    
    # 统计显著性
    p_value: float                        # P值（检验β是否显著不为0）
    is_significant: bool                  # 是否统计显著(p<0.05)
    
    # 辅助信息
    stock_volatility: float               # 个股波动率σ_i (年化%)
    index_volatility: float              # 指数波动率σ_S (年化%)
    
    # 分类标签
    category: StockCategory
    
    # 元数据
    lookback_days: int                    # 回溯天数
    sample_size: int                      # 有效样本数
    calculation_date: date


@dataclass
class SectorBetaMatrix:
    """
    板块内所有成分股的Beta-Correlation矩阵
    
    包含：
    - 每只股票的Beta和r值
    - 股票间的相关性子矩阵（可选）
    - 整体分布统计
    """
    sector_code: str
    analysis_date: date
    
    # 单股结果列表
    results: List[BetaCorrelationResult]
    
    # 分布统计
    beta_distribution: Dict[str, float]   # {mean, std, min, max}
    corr_distribution: Dict[str, float]  # {mean, std, min, max}
    
    # 分类汇总
    category_counts: Dict[StockCategory, int]  # 各类别数量
    
    # 关键发现
    top_leaders: List[BetaCorrelationResult]      # 高β高r的真龙头
    defensive_stocks: List[BetaCorrelationResult]  # 负β的对冲股
    zombie_stocks: List[BetaCorrelationResult]     # 低相关的僵尸股
    
    # 矩阵数据（可选，用于高级分析）
    correlation_matrix: Optional[np.ndarray] = None


class BetaCorrelationAnalyzer:
    """
    Beta系数与相关系数计算引擎
    
    功能清单：
    1. 计算个股相对板块的Beta系数
    2. 计算皮尔逊相关系数
    3. 统计显著性检验
    4. 自动分类（龙头/中军/僵尸/对冲）
    5. 批量分析与排名
    6. 滚动窗口动态Beta追踪
    """
    
    def __init__(
        self,
        default_lookback: int = 60,         # 默认回溯交易日数（约3个月）
        significance_level: float = 0.05,   # 显著性水平
        annualization_factor: int = 252,    # 年化因子（交易日数）
        min_samples: int = 20,              # 最小有效样本数
    ):
        self.default_lookback = default_lookback
        self.significance_level = significance_level
        self.annualization_factor = annualization_factor
        self.min_samples = min_samples
    
    def calculate_returns(
        self,
        prices: Union[List[float], np.ndarray],
        method: str = "simple"              # simple或log
    ) -> np.ndarray:
        """
        计算价格收益率序列
        
        :param prices: 价格序列
        :param method: 收益率类型 ("simple"简单收益率 或 "log"对数收益率)
        :return: 收益率数组
        """
        arr = np.array(prices, dtype=np.float64)
        
        if len(arr) < 2:
            return np.array([])
        
        if method == "log":
            # 对数收益率：ln(P_t / P_{t-1})
            returns = np.log(arr[1:] / arr[:-1])
        else:
            # 简单收益率：(P_t - P_{t-1}) / P_{t-1}
            returns = np.diff(arr) / arr[:-1]
        
        # 处理极端值（停牌导致的价格不变）
        returns = np.where(np.abs(returns) > 0.2, np.nan, returns)  # 涨跌停标记为NaN
        
        return returns
    
    def calculate_single_stock_metrics(
        self,
        stock_returns: Union[List[float], np.ndarray],
        index_returns: Union[List[float], np.ndarray],
        stock_name: str = "",
        stock_code: str = "",
    ) -> BetaCorrelationResult:
        """
        计算单只股票的Beta和相关系数
        
        完整流程：
        1. 数据清洗（对齐长度、处理NaN）
        2. 计算协方差Cov(R_i, R_S)和方差Var(R_S)
        3. Beta = Cov / Var(Index)
        4. Correlation = Cov / (σ_i × σ_S)
        5. t检验判断显著性
        6. 分类标签判定
        
        :param stock_returns: 个股收益率序列
        :param index_returns: 板块指数收益率序列
        :return: BetaCorrelationResult对象
        """
        # 数据预处理
        s_ret = np.array(stock_returns, dtype=np.float64)
        idx_ret = np.array(index_returns, dtype=np.float64)
        
        n = len(s_ret)
        
        # 长度对齐（取较短者）
        min_len = min(len(s_ret), len(idx_ret))
        s_ret = s_ret[:min_len]
        idx_ret = idx_ret[:min_len]
        
        # 处理NaN值（停牌等导致的缺失）
        valid_mask = ~(np.isnan(s_ret) | np.isnan(idx_ret))
        s_clean = s_ret[valid_mask]
        idx_clean = idx_ret[valid_mask]
        
        sample_size = len(s_clean)
        
        if sample_size < self.min_samples:
            return BetaCorrelationResult(
                stock_code=stock_code,
                stock_name=stock_name,
                beta=0.0,
                correlation=0.0,
                p_value=1.0,
                is_significant=False,
                stock_volatility=0.0,
                index_volatility=0.0,
                category=StockCategory.UNCORRELATED,
                lookback_days=self.default_lookback,
                sample_size=sample_size,
                calculation_date=date.today(),
            )
        
        # ====== 计算协方差和方差 ======
        covariance = np.cov(s_clean, idx_clean, ddof=0)[0, 1]
        var_index = np.var(idx_clean, ddof=0)
        var_stock = np.var(s_clean, ddof=0)
        
        # 防止除零
        if var_index < 1e-8 or var_stock < 1e-8:
            return BetaCorrelationResult(
                stock_code=stock_code,
                stock_name=stock_name,
                beta=1.0,  # 无波动时默认中性
                correlation=0.0,
                p_value=1.0,
                is_significant=False,
                stock_volatility=0.0,
                index_volatility=0.0,
                category=StockCategory.ZOMBIE_STOCK,
                lookback_days=self.default_lookback,
                sample_size=sample_size,
                calculation_date=date.today(),
            )
        
        # ====== Beta系数 ======
        beta = covariance / var_index
        
        # ====== 相关系数 ======
        std_stock = np.sqrt(var_stock)
        std_index = np.sqrt(var_index)
        correlation = covariance / (std_stock * std_index)
        
        # 相关系数截断到[-1, 1]（数值误差修正）
        correlation = max(-1.0, min(1.0, correlation))
        
        # ====== 统计显著性检验（t检验）======
        # H0: β = 0 （个股与指数无系统性关系）
        # t统计量 = β × sqrt(Var(S) × (n-2) / Var(residuals))
        residuals = s_clean - beta * idx_clean
        var_residuals = np.var(residuals, ddof=0)
        
        if var_residuals > 1e-8:
            se_beta = np.sqrt(var_residuals / ((n - 2) * var_index))
            t_statistic = beta / se_beta if se_beta > 0 else 0
            
            # 双侧t检验p值
            try:
                p_value = 2 * (1 - scipy_stats.t.cdf(abs(t_statistic), df=n - 2))
            except:
                p_value = 1.0
        else:
            p_value = 0.0  # 拟合完美时认为显著
            t_statistic = float('inf')
        
        is_significant = p_value < self.significance_level
        
        # 年化波动率
        stock_vol = std_stock * np.sqrt(self.annualization_factor) * 100
        index_vol = std_index * np.sqrt(self.annualization_factor) * 100
        
        # ====== 分类判定 ======
        category = self._classify_stock(beta, correlation)
        
        return BetaCorrelationResult(
            stock_code=stock_code,
            stock_name=stock_name,
            beta=round(float(beta), 4),
            correlation=round(float(correlation), 4),
            p_value=round(float(p_value), 6),
            is_significant=is_significant,
            stock_volatility=round(float(stock_vol), 2),
            index_volatility=round(float(index_vol), 2),
            category=category,
            lookback_days=self.default_lookback,
            sample_size=sample_size,
            calculation_date=date.today(),
        )
    
    def _classify_stock(
        self,
        beta: float,
        correlation: float,
    ) -> StockCategory:
        """
        基于Beta和Correlation进行股票角色分类
        
        判定规则：
        | Beta条件     | Correlation条件 | 类别              |
        |--------------|----------------|-------------------|
        | > 1.2        | > 0.8          | HIGH_BETA_LEADER |
        | 0.8 ~ 1.2    | > 0.7          | CORE_HOLDING      |
        | < 0          | -              | DEFENSIVE_HEDGE  |
        | < 0.5        | < 0.3          | ZOMBIE_STOCK      |
        | 其他          | 其他            | UNCORRELATED      |
        """
        abs_corr = abs(correlation)
        
        if beta > 1.2 and abs_corr > 0.8:
            return StockCategory.HIGH_BETA_LEADER
        elif 0.8 <= beta <= 1.2 and abs_corr > 0.7:
            return StockCategory.CORE_HOLDING
        elif beta < 0 and abs_corr > 0.5:
            return StockCategory.DEFENSIVE_HEDGE
        elif abs(beta) < 0.5 and abs_corr < 0.3:
            return StockCategory.ZOMBIE_STOCK
        else:
            return StockCategory.UNCORRELATED
    
    async def analyze_sector_batch(
        self,
        sector_code: str,
        stocks_data: List[Dict[str, Any]],
        index_prices: List[float],
    ) -> SectorBetaMatrix:
        """
        批量分析板块内所有成分股的Beta和Correlation
        
        流程：
        1. 计算指数收益率
        2. 对每只股票计算收益率并调用单股分析方法
        3. 汇总统计分布
        4. 分类计数
        5. 识别关键个股
        
        :param sector_code: 板块代码
        :param stocks_data: [{
            "stock_code": str,
            "stock_name": str,
            "prices": [float],  # 价格序列（与index_prices同长）
        }, ...]
        :param index_prices: 板块指数价格序列
        :return: SectorBetaMatrix对象
        """
        # 计算指数收益率
        index_returns = self.calculate_returns(index_prices)
        
        results = []
        
        for stock in stocks_data:
            stock_code = stock['stock_code']
            stock_name = stock.get('stock_name', '')
            stock_prices = stock.get('prices', [])
            
            if not stock_prices or len(stock_prices) < 10:
                continue
                
            stock_returns = self.calculate_returns(stock_prices)
            
            result = self.calculate_single_stock_metrics(
                stock_returns=stock_returns,
                index_returns=index_returns,
                stock_code=stock_code,
                stock_name=stock_name,
            )
            
            results.append(result)
        
        if not results:
            raise ValueError("没有有效的股票数据进行Beta分析")
        
        # 提取Beta和Correlation值用于统计分析
        betas = np.array([r.beta for r in results])
        corrs = np.array([r.correlation for r in results])
        
        # 分布统计
        beta_dist = {
            "mean": round(float(np.mean(betas)), 4),
            "std": round(float(np.std(betas)), 4),
            "min": round(float(np.min(betas)), 4),
            "max": round(float(np.max(betas)), 4),
            "median": round(float(np.median(betas)), 4),
        }
        
        corr_dist = {
            "mean": round(float(np.mean(corrs)), 4),
            "std": round(float(np.std(corrs)), 4),
            "min": round(float(np.min(corrs)), 4),
            "max": round(float(np.max(corrs)), 4),
            "median": round(float(np.median(corrs)), 4),
        }
        
        # 分类计数
        category_counts = {}
        for result in results:
            cat = result.category
            category_counts[cat] = category_counts.get(cat, 0) + 1
        
        # 识别关键个股
        # 真龙头：高β + 高r + 显著
        leaders = [
            r for r in results 
            if r.category == StockCategory.HIGH_BETA_LEADER 
            and r.is_significant
        ]
        leaders.sort(key=lambda x: x.beta, reverse=True)
        
        # 对冲股：负β
        defensives = [
            r for r in results 
            if r.category == StockCategory.DEFENSIVE_HEDGE
        ]
        defensives.sort(key=lambda x: x.beta)
        
        # 僵尸股：低β + 低r
        zombies = [
            r for r in results 
            if r.category == StockCategory.ZOMBIE_STOCK
        ]
        zombies.sort(key=lambda x: abs(x.correlation))
        
        return SectorBetaMatrix(
            sector_code=sector_code,
            analysis_date=date.today(),
            results=results,
            beta_distribution=beta_dist,
            corr_distribution=corr_dist,
            category_counts=category_counts,
            top_leaders=leaders[:5],
            defensive_stocks=defensives[:5],
            zombie_stocks=zombies[:5],
        )
    
    def calculate_rolling_beta(
        self,
        stock_prices: List[float],
        index_prices: List[float],
        window: int = 20,
    ) -> List[Tuple[float, float]]:
        """
        计算滚动窗口Beta（动态Beta追踪）
        
        用途：
        - 监控Beta的时间变化趋势
        - 发现Beta突然跳变（可能预示风格切换）
        - 用于动态调仓策略
        
        :param stock_prices: 个股价格序列
        :param index_prices: 指数价格序列
        :param window: 滚动窗口大小（交易日数）
        :return: [(beta_1, corr_1), (beta_2, corr_2), ...]
        """
        s_returns = self.calculate_returns(stock_prices)
        i_returns = self.calculate_returns(index_prices)
        
        rolling_betas = []
        
        for i in range(window, len(s_returns)):
            window_s = s_returns[i-window:i]
            window_i = i_returns[i-window:i]
            
            result = self.calculate_single_stock_metrics(window_s, window_i)
            rolling_betas.append((result.beta, result.correlation))
        
        return rolling_betas


# 便捷函数：API输出
async def get_sector_beta_analysis(
    sector_code: str,
    stocks_data: List[Dict[str, Any]],
    index_prices: List[float],
) -> Dict[str, Any]:
    """
    获取板块Beta分析的API友好格式
    """
    analyzer = BetaCorrelationAnalyzer()
    matrix = await analyzer.analyze_sector_batch(
        sector_code=sector_code,
        stocks_data=stocks_data,
        index_prices=index_prices,
    )
    
    output = {
        "sector": matrix.sector_code,
        "analysis_date": str(matrix.analysis_date),
        "total_analyzed": len(matrix.results),
        
        "distribution_stats": {
            "beta": matrix.beta_distribution,
            "correlation": matrix.corr_distribution,
        },
        
        "category_breakdown": {
            cat.value: count 
            for cat, count in matrix.category_counts.items()
        },
        
        "high_beta_leaders": [
            {
                "stock_code": l.stock_code,
                "name": l.stock_name,
                "beta": l.beta,
                "correlation": l.correlation,
                "volatility": f"{l.stock_volatility:.1f}%",
                "significant": l.is_significant,
                "interpretation": (
                    f"高弹性先锋！β={l.beta:.2f}，"
                    f"对板块变动高度敏感(r={l.correlation:.2f})。"
                    f"{'适合进攻配置' if l.beta > 1.5 else '稳健弹性标的'}"
                ),
            }
            for l in matrix.top_leaders
        ],
        
        "defensive_hedges": [
            {
                "stock_code": d.stock_code,
                "name": d.stock_name,
                "beta": d.beta,
                "correlation": d.correlation,
                "interpretation": (
                    f"️ 防御属性！β={d.beta:.2f}<0，"
                    f"与板块走势相反(r={d.correlation:.2f})。"
                    f"可用于对冲系统性风险"
                ),
            }
            for d in matrix.defensive_stocks
        ],
        
        "zombie_stocks": [
            {
                "stock_code": z.stock_code,
                "name": z.stock_name,
                "beta": z.beta,
                "correlation": z.correlation,
                "warning": (
                    f"边缘化！β={z.beta:.2f}且|r|={abs(z.correlation):.2f}<0.3，"
                    f"与板块几乎无关，可能是伪概念股或流动性枯竭"
                ),
            }
            for z in matrix.zombie_stocks
        ],
        
        "summary": _generate_beta_summary(matrix),
    }
    
    return output


def _generate_beta_summary(matrix: SectorBetaMatrix) -> str:
    """生成Beta分析文字摘要"""
    beta_mean = matrix.beta_distribution.get('mean', 0)
    beta_std = matrix.beta_distribution.get('std', 0)
    leader_count = len(matrix.top_leaders)
    zombie_count = len(matrix.zombie_stocks)
    
    summary = (
        f"Beta矩阵分析结果:\n"
        f"   平均β={beta_mean:.2f}(±{beta_std:.2f})\n"
        f"   发现{leader_count}只高弹性先锋\n"
        f"   {zombie_count}只僵尸边缘股需警惕\n"
        f"   建议：进攻选高β龙头，防守配低β对冲"
    )
    
    return summary


__all__ = [
    'BetaCorrelationAnalyzer',
    'SectorBetaMatrix',
    'get_sector_beta_analysis',
]
