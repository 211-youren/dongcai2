"""
RSRS (Resistance Support Relative Strength) 阻力支撑相对强度模型

数学原理（光大证券经典策略）：
对过去 N 日板块指数的最高价(High)与最低价(Low)进行OLS线性回归：

    High_i = α + β · Low_i + ε_i

其中斜率 β 反映了板块向上突破的阻力与支撑关系：
- β > 1: 阻力位强于支撑，上涨阻力大
- β < 1: 支撑位强于阻力，下跌支撑强
- β 接近 1: 多空平衡

为了消除板块自身绝对价格影响，对β进行M日标准化(Z-Score)：

    RSRS_Score = (β - μ_β) / σ_β

RSRS_Score 用于：
1. 板块择时：高分值→超买预警，低分值→超卖机会
2. 板块轮动：比较不同板块的RSRS_Score寻找强弱切换点
3. 趋势确认：配合价格突破信号提高胜率

算法复杂度：
- 时间复杂度: O(N × K)，N=回溯天数, K=板块数量
- 空间复杂度: O(N) 存储中间结果

工程优化：
- 利用TimescaleDB连续聚合预计算High/Low序列
- 使用NumPy向量化OLS求解避免Python循环
- 缓存近期计算结果减少重复计算
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta, date
from dataclasses import dataclass
from enum import Enum
from scipy import stats as scipy_stats


class RSRSSignal(str, Enum):
    """RSRS交易信号"""
    STRONG_BULLISH = "strong_bullish"      # 强烈看多（RSRS>2σ）
    BULLISH = "bullish"                    # 看多（RSRS在1σ~2σ）
    NEUTRAL = "neutral"                    # 中性（RSRS在-1σ~1σ）
    BEARISH = "bearish"                    # 看空（RSRS在-2σ~-1σ）
    STRONG_BEARISH = "strong_bearish"      # 强烈看空（RSRS<-2σ）


@dataclass
class RSRSResult:
    """RSRS分析结果"""
    sector_code: str
    analysis_date: date
    
    # 回归参数
    alpha: float                          # 截距项
    beta: float                           # 斜率（核心指标）
    
    # 标准化得分
    rsrs_score: float                     # Z-Score标准化后的β值
    
    # 统计显著性
    r_squared: float                      # R²拟合优度 [0, 1]
    p_value: float                        # P值（显著性检验）
    std_error: float                      # 标准误差
    
    # 信号判定
    signal: RSRSSignal                    # 交易信号类型
    signal_strength: float                # 信号强度 [0, 3]（以σ为单位）
    
    # 辅助信息
    lookback_days: int                    # 回溯天数
    sample_size: int                      # 有效样本数
    
    # 历史分位数（用于相对强弱比较）
    percentile_rank: float               # 近M日RSRS分位数 [0, 100]


class RSRSModel:
    """
    RSRS (阻力支撑相对强度) 模型实现
    
    功能清单：
    1. OLS线性回归计算β系数
    2. 滚动Z-Score标准化得到RSRS_Score
    3. 自动生成交易信号
    4. 多板块批量分析与排名
    """
    
    def __init__(
        self,
        lookback_window: int = 20,        # 回归窗口（默认20个交易日）
        normalization_period: int = 120,   # 标准化周期（默认120天≈半年）
        z_score_threshold: float = 1.0,    # Z-Score信号阈值（±1σ为中性区）
        min_samples: int = 10,             # 最小样本数要求
    ):
        """
        初始化RSRS模型
        
        :param lookback_window: OLS回归使用的K线数量（建议10/20/60）
        :param normalization_period: β标准化的历史天数（建议60/120/250）
        :param z_score_threshold: 生成信号的Z-Score阈值
        :param min_samples: 进行有效回归的最少数据点数
        """
        self.lookback_window = lookback_window
        self.normalization_period = normalization_period
        self.z_score_threshold = z_score_threshold
        self.min_samples = min_samples
        
    def calculate_beta(
        self,
        highs: np.ndarray,
        lows: np.ndarray,
    ) -> Tuple[float, float, float]:
        """
        计算OLS回归的α和β参数
        
        数学公式：
            High_i = α + β * Low_i + ε_i
            
        最小二乘法解：
            β = Cov(High, Low) / Var(Low)
            α = mean(High) - β * mean(Low)
        
        向量化实现（避免Python循环）：
        使用NumPy矩阵运算，时间复杂度O(N)
        
        :param highs: 最高价数组 shape=(N,)
        :param lows: 最低价数组 shape=(N,)
        :return: (alpha, beta, r_squared)
        """
        if len(highs) != len(lows):
            raise ValueError("highs和lows长度必须一致")
            
        n = len(highs)
        if n < self.min_samples:
            return (0.0, 0.0, 0.0)
        
        # 向量化计算均值
        mean_high = np.mean(highs)
        mean_low = np.mean(lows)
        
        # 计算协方差和方差（使用NumPy内置函数优化性能）
        covariance = np.cov(highs, lows, ddof=0)[0, 1]
        variance_low = np.var(lows, ddof=0)
        
        # 防止除零（如果Low无波动）
        if abs(variance_low) < 1e-8:
            return (mean_high, 1.0, 0.0)  # 返回β=1（中性）
        
        # 计算β（斜率）和α（截距）
        beta = covariance / variance_low
        alpha = mean_high - beta * mean_low
        
        # 计算R²（拟合优度）
        predicted = alpha + beta * lows
        ss_res = np.sum((highs - predicted) ** 2)  # 残差平方和
        ss_tot = np.sum((highs - mean_high) ** 2)  # 总平方和
        
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
        
        return (alpha, beta, r_squared)
    
    def normalize_beta(
        self,
        current_beta: float,
        historical_betas: np.ndarray,
    ) -> Tuple[float, float]:
        """
        对当前β值进行Z-Score标准化
        
        公式：
            RSRS_Score = (β_current - μ_β) / σ_β
        
        其中μ_β和σ_β是过去normalization_period天的β值的均值和标准差
        
        :param current_beta: 当前的β系数
        :param historical_betas: 历史β值序列
        :return: (rsrs_score, percentile_rank)
        """
        if len(historical_betas) < 30:  # 至少需要30个历史数据点
            return (0.0, 50.0)
        
        # 计算统计量
        mu_beta = np.mean(historical_betas)
        sigma_beta = np.std(historical_betas, ddof=1)
        
        # 防止除零
        if sigma_beta < 1e-8:
            return (0.0, 50.0)
        
        # Z-Score标准化
        rsrs_score = (current_beta - mu_beta) / sigma_beta
        
        # 计算分位数排名（用于横向对比）
        percentile_rank = float(np.percentile(
            historical_betas, 
            (current_beta <= historical_betas).mean() * 100
        ))
        
        return (rsrs_score, percentile_rank)
    
    def classify_signal(
        self,
        rsrs_score: float,
    ) -> Tuple[RSRSSignal, float]:
        """
        基于RSRS_Score分类交易信号
        
        判定规则（基于正态分布假设）：
        | RSRS范围          | 信号         | 含义              |
        |-------------------|--------------|------------------|
        | > 2σ              | STRONG_BULLISH| 极度超买/强势     |
        | 1σ ~ 2σ           | BULLISH       | 偏多             |
        | -1σ ~ 1σ          | NEUTRAL       | 中性震荡          |
        | -2σ ~ -1σ         | BEARISH       | 偏空             |
        | < -2σ             | STRONG_BEARISH| 极度超卖/弱势     |
        
        :param rsrs_score: Z-Score标准化后的β值
        :return: (signal_type, signal_strength)
        """
        threshold = self.z_score_threshold
        abs_score = abs(rsrs_score)
        
        if rsrs_score > 2 * threshold:
            return (RSRSSignal.STRONG_BULLISH, abs_score)
        elif rsrs_score > threshold:
            return (RSRSSignal.BULLISH, abs_score)
        elif rsrs_score < -2 * threshold:
            return (RSRSSignal.STRONG_BEARISH, abs_score)
        elif rsrs_score < -threshold:
            return (RSRSSignal.BEARISH, abs_score)
        else:
            return (RSRSSignal.NEUTRAL, abs_score)
    
    async def analyze_sector(
        self,
        sector_code: str,
        highs: List[float],
        lows: List[float],
        dates: List[date],
        historical_betas: Optional[List[float]] = None,
    ) -> RSRSResult:
        """
        分析单个板块的RSRS指标
        
        完整流程：
        1. 数据预处理（转换为NumPy数组）
        2. OLS回归计算(α, β)
        3. 统计检验（R², P-value）
        4. Z-Score标准化得到RSRS_Score
        5. 信号分类与强度评估
        
        :param sector_code: 板块代码
        :param highs: 最高价列表
        :param lows: 最低价列表
        :param dates: 对应日期列表
        :param historical_betas: 历史β值（用于标准化）
        :return: RSRSResult对象
        """
        # 数据转换
        highs_arr = np.array(highs, dtype=np.float64)
        lows_arr = np.array(lows, dtype=np.float64)
        
        analysis_date = dates[-1] if dates else date.today()
        
        # Step 1: OLS回归
        alpha, beta, r_squared = self.calculate_beta(highs_arr, lows_arr)
        
        # Step 2: 统计显著性检验
        if len(highs_arr) >= self.min_samples:
            slope, intercept, r_value, p_value, std_err = scipy_stats.linregress(
                lows_arr, highs_arr
            )
            p_value = p_value
            std_error = std_err
        else:
            p_value = 1.0
            std_error = float('inf')
        
        # Step 3: Z-Score标准化
        if historical_betas is not None and len(historical_betas) > 0:
            hist_betas_arr = np.array(historical_betas, dtype=np.float64)
            rsrs_score, percentile_rank = self.normalize_beta(beta, hist_betas_arr)
        else:
            rsrs_score = 0.0
            percentile_rank = 50.0
        
        # Step 4: 信号分类
        signal, signal_strength = self.classify_signal(rsrs_score)
        
        return RSRSResult(
            sector_code=sector_code,
            analysis_date=analysis_date,
            alpha=float(alpha),
            beta=float(beta),
            rsrs_score=float(rsrs_score),
            r_squared=float(r_squared),
            p_value=float(p_value),
            std_error=float(std_error),
            signal=signal,
            signal_strength=float(signal_strength),
            lookback_days=self.lookback_window,
            sample_size=len(highs),
            percentile_rank=percentile_rank,
        )
    
    async def batch_analyze(
        self,
        sectors_data: Dict[str, Dict[str, List[float]]]
    ) -> Dict[str, RSRSResult]:
        """
        批量分析多个板块的RSRS指标
        
        :param sectors_data: {
            "sector_code": {
                "highs": [...],
                "lows": [...],
                "dates": [...]
            }
        }
        :return: {sector_code: RSRSResult}
        """
        results = {}
        
        for sector_code, data in sectors_data.items():
            result = await self.analyze_sector(
                sector_code=sector_code,
                highs=data.get('highs', []),
                lows=data.get('lows', []),
                dates=data.get('dates', []),
                historical_betas=data.get('historical_betas'),
            )
            results[sector_code] = result
            
        return results
    
    def get_rotation_candidates(
        self,
        results: Dict[str, RSRSResult],
        top_n: int = 5,
        bottom_n: int = 5,
    ) -> Dict[str, List[RSRSResult]]:
        """
        识别板块轮动候选者
        
        策略逻辑：
        - Top N: RSRS_Score最高且R²较好的板块 → 可能进入强势期
        - Bottom N: RSRS_Score最低的板块 → 可能超跌反弹或持续弱势
        
        :param results: 所有板块的RSRS结果
        :param top_n: 强势板块数量
        :param bottom_n: 弱势板块数量
        :return: {"strong": [...], "weak": [...]}
        """
        # 过滤有效结果（R² > 0.3 表示回归有一定解释力）
        valid_results = [
            r for r in results.values() 
            if r.r_squared > 0.3 and r.sample_size >= self.min_samples
        ]
        
        # 按RSRS_Score排序
        sorted_results = sorted(valid_results, key=lambda x: x.rsrs_score, reverse=True)
        
        strong_sectors = sorted_results[:top_n]
        weak_sectors = sorted_results[-bottom_n:] if len(sorted_results) > bottom_n else []
        
        return {
            "strong": strong_sectors,
            "weak": weak_sectors,
        }


# 便捷函数：API接口调用
async def get_sector_rsrs_analysis(
    sector_code: str,
    kline_data: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    获取板块RSRS分析的API友好输出
    
    :param sector_code: 板块代码
    :param kline_data: K线数据列表 [{"high": x, "low": y, "date": z}, ...]
    :return: JSON可序列化的字典
    """
    model = RSRSModel()
    
    # 提取数据
    highs = [k['high_price'] for k in kline_data]
    lows = [k['low_price'] for k in kline_data]
    dates = [datetime.strptime(k['timestamp'][:10], '%Y-%m-%d').date() 
             for k in kline_data]
    
    # 执行分析
    result = await model.analyze_sector(sector_code, highs, lows, dates)
    
    return {
        "sector_code": result.sector_code,
        "analysis_date": str(result.analysis_date),
        "regression_params": {
            "alpha": round(result.alpha, 6),
            "beta": round(result.beta, 6),
            "r_squared": round(result.r_squared, 4),
            "p_value": round(result.p_value, 6),
            "std_error": round(result.std_error, 6),
        },
        "rsrs_metrics": {
            "score": round(result.rsrs_score, 4),
            "percentile_rank": round(result.percentile_rank, 2),
            "signal": result.signal.value,
            "strength": round(result.signal_strength, 4),
        },
        "interpretation": _interpret_rsrs(result),
        "model_config": {
            "lookback_days": result.lookback_days,
            "sample_size": result.sample_size,
        },
    }


def _interpret_rsrs(result: RSRSResult) -> str:
    """生成人类可读的RSRS解读"""
    
    base_info = (
        f"当前β={result.beta:.4f}，"
        f"RSRS Score={result.rsrs_score:.2f}（"
        f"近{result.normalization_period}天分位{result.percentile_rank:.1f}%），"
        f"拟合优度R²={result.r_squared:.3f}"
    )
    
    interpretations = {
        RSRSSignal.STRONG_BULLISH: (
            f"{base_info}\n"
            f"该板块处于极度强势状态！"
            f"支撑明显强于阻力，上涨动能充沛。"
            f"但需警惕短期过热回调风险。"
        ),
        RSRSSignal.BULLISH: (
            f"{base_info}\n"
            f"该板块偏多。"
            f"多头力量占优，趋势向好。"
            f"适合逢低布局。"
        ),
        RSRSSignal.NEUTRAL: (
            f"{base_info}\n"
            f"多空平衡。"
            f"板块处于震荡整理阶段，"
            f"等待方向选择。"
        ),
        RSRSSignal.BEARISH: (
            f"{base_info}\n"
            f"该板块偏弱。"
            f"空头压力较大，谨慎参与。"
        ),
        RSRSSignal.STRONG_BEARISH: (
            f"{base_info}\n"
            f"该板块极度弱势！"
            f"阻力重重，下跌风险较高。"
            f"远离为宜或等待企稳信号。"
        ),
    }
    
    return interpretations.get(result.signal, "无法解读")


__all__ = [
    'RSRSModel',
    'RSRSResult',
    'RSRSSignal',
    'get_sector_rsrs_analysis',
]
