"""
资金流速与加速度分析器 (Speed of Flow / Acceleration of Flow)

数学原理：
设 T 时刻板块的累计主力资金净流入为 F_T，则 t 周期内的：

一阶导数（速度）: SoF_T = (F_T - F_{T-t}) / t
二阶导数（加速度）: AoF_T = (SoF_T - SoF_{T-t}) / t

工程实现：
- 利用 Redis ZSET 保留盘中过去 N 小时的时序数据
- 滑窗计算斜率，捕捉"抢筹"与"砸盘"行为
- 识别 AoF > 0 且连续抬升的板块作为"主力突击"信号

时间复杂度：O(W) 其中 W 为滑窗大小
空间复杂度：O(N) 其中 N 为缓存数据点数
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

from infrastructure.cache.redis_client import cache_manager


class FlowSignalType(str, Enum):
    """资金流向信号类型"""
    AGGRESSIVE_BUYING = "aggressive_buying"      # 主力抢筹（AoF>0且加速）
    STEADY_INFLOW = "steady_inflow"                # 稳定流入（SoF>0但减速）
    NEUTRAL = "neutral"                             # 中性震荡
    SELLING_PRESSURE = "selling_pressure"          # 砸盘出逃（AoF<0且加速）
    PANIC_SELLING = "panic_selling"                # 恐慌抛售（急剧流出）


@dataclass
class FlowVelocityMetrics:
    """资金流速指标"""
    timestamp: datetime
    sector_code: str
    
    # 原始数据
    cumulative_net_inflow: float      # 累计净流入(万元)
    
    # 一阶导数（速度）
    speed_of_flow: float              # SoF: 资金流速(万元/分钟)
    
    # 二阶导数（加速度）
    acceleration_of_flow: float       # AoF: 资金加速度(万元/分钟²)
    
    # 信号判定
    signal_type: FlowSignalType
    signal_strength: float             # 信号强度 [0, 1]
    
    # 辅助指标
    flow_momentum: float               # 流量动量（SoF * 权重）
    volatility_index: float            # 波动率指数


class FundFlowVelocityAnalyzer:
    """
    资金流速与加速度分析器
    
    核心功能：
    1. 实时计算板块资金流速（一阶导数）
    2. 计算资金加速度（二阶导数）
    3. 生成交易信号（抢筹/砸盘/中性）
    4. Redis时序数据管理（ZSET存储）
    """
    
    def __init__(
        self,
        window_minutes: int = 60,        # 滑窗大小（分钟）
        sampling_interval: int = 5,      # 采样间隔（分钟）
        acceleration_threshold: float = 0.0,  # 加速度阈值
    ):
        """
        初始化分析器
        
        :param window_minutes: 滑窗时间窗口（默认60分钟=1小时）
        :param sampling_interval: 数据采样频率（默认5分钟）
        :param acceleration_threshold: 加速度信号阈值
        """
        self.window_minutes = window_minutes
        self.sampling_interval = sampling_interval
        self.acceleration_threshold = acceleration_threshold
        
        # Redis Key前缀
        self.redis_key_prefix = "flow:velocity:"
        
    async def record_flow_data(
        self,
        sector_code: str,
        net_inflow: float,
        timestamp: datetime = None
    ):
        """
        记录资金流向数据到Redis时序队列（ZSET）
        
        使用Redis Sorted Set按时间戳排序存储，
        支持高效的范围查询和自动过期
        
        :param sector_code: 板块代码
        :param net_inflow: 主力净流入(万元)
        :param timestamp: 时间戳（默认当前时间）
        """
        if timestamp is None:
            timestamp = datetime.utcnow()
            
        redis_key = f"{self.redis_key_prefix}{sector_code}"
        
        # 将时间戳转换为score（Unix时间戳浮点数）
        score = timestamp.timestamp()
        
        # 存储为JSON字符串
        value = json.dumps({
            "net_inflow": net_inflow,
            "timestamp": timestamp.isoformat(),
        })
        
        # 写入ZSET（有序集合）
        redis_client = await cache_manager.get_redis()
        await redis_client.zadd(redis_key, {value: score})
        
        # 设置过期时间（保留最近24小时的数据）
        await redis_client.expire(redis_key, 86400)  # 24小时TTL
        
    async def calculate_velocity(
        self,
        sector_code: str,
        lookback_minutes: int = None
    ) -> FlowVelocityMetrics:
        """
        计算指定板块的资金流速与加速度
        
        数学公式：
        SoF(t) = [F(t) - F(t - Δt)] / Δt     （一阶导数/速度）
        AoF(t) = [SoF(t) - SoF(t - Δt)] / Δt   （二阶导数/加速度）
        
        :param sector_code: 板块代码
        :param lookback_minutes: 回溯时间（默认使用初始化时的window_minutes）
        :return: 流速指标对象
        """
        if lookback_minutes is None:
            lookback_minutes = self.window_minutes
            
        redis_key = f"{self.redis_key_prefix}{sector_code}"
        
        # 从Redis获取时间范围内的数据
        now = datetime.utcnow()
        start_time = now - timedelta(minutes=lookback_minutes)
        min_score = start_time.timestamp()
        max_score = now.timestamp()
        
        # ZRANGEBYSCORE 获取范围内的所有数据点
        redis_client = await cache_manager.get_redis()
        raw_data = await redis_client.zrangebyscore(
            redis_key, min=min_score, max=max_score
        )
        
        if not raw_data or len(raw_data) < 3:
            # 数据不足，返回空指标
            return FlowVelocityMetrics(
                timestamp=now,
                sector_code=sector_code,
                cumulative_net_inflow=0.0,
                speed_of_flow=0.0,
                acceleration_of_flow=0.0,
                signal_type=FlowSignalType.NEUTRAL,
                signal_strength=0.0,
                flow_momentum=0.0,
                volatility_index=0.0,
            )
        
        # 解析JSON数据并构建时间序列
        time_series = []
        for item in raw_data:
            try:
                data = json.loads(item) if isinstance(item, str) else item
                ts = datetime.fromisoformat(data['timestamp'])
                inflow = data['net_inflow']
                time_series.append((ts, inflow))
            except (json.JSONDecodeError, KeyError):
                continue
                
        # 按时间戳排序
        time_series.sort(key=lambda x: x[0])
        
        # 提取数值序列
        timestamps = [ts for ts, _ in time_series]
        inflows = [inf for _, inf in time_series]
        
        # 计算累计值（用于计算速度）
        cumulative = np.cumsum(inflows)
        
        # ====== 计算一阶导数（速度 SoF）======
        # 使用中心差分法提高精度
        dt = self.sampling_interval  # 时间步长（分钟）
        
        if len(cumulative) >= 2:
            # SoF = dF/dt ≈ (F[t] - F[t-Δt]) / Δt
            speeds = np.diff(cumulative) / dt
            current_speed = speeds[-1] if len(speeds) > 0 else 0.0
        else:
            current_speed = 0.0
            
        # ====== 计算二阶导数（加速度 AoF）======
        if len(speeds) >= 2:
            # AoF = d(SoF)/dt ≈ (SoF[t] - SoF[t-Δt]) / Δt
            accelerations = np.diff(speeds) / dt
            current_acceleration = accelerations[-1] if len(accelerations) > 0 else 0.0
        else:
            current_acceleration = 0.0
        
        # ====== 信号判定逻辑 ======
        signal_type, signal_strength = self._classify_signal(
            current_speed, 
            current_acceleration,
            inflows
        )
        
        # ====== 辅助指标计算 ======
        flow_momentum = current_speed * abs(current_acceleration) ** 0.5
        
        # 波动率（基于近期inflows的标准差）
        if len(inflows) >= 5:
            recent_inflows = np.array(inflows[-5:])
            volatility_index = np.std(recent_inflows) / (np.mean(np.abs(recent_inflows)) + 1e-6)
        else:
            volatility_index = 0.0
        
        return FlowVelocityMetrics(
            timestamp=now,
            sector_code=sector_code,
            cumulative_net_inflow=cumulative[-1],
            speed_of_flow=float(current_speed),
            acceleration_of_flow=float(current_acceleration),
            signal_type=signal_type,
            signal_strength=signal_strength,
            flow_momentum=float(flow_momentum),
            volatility_index=float(volatility_index),
        )
    
    def _classify_signal(
        self,
        speed: float,
        acceleration: float,
        recent_inflows: List[float],
    ) -> Tuple[FlowSignalType, float]:
        """
        基于速度和加速度分类信号类型
        
        判定规则矩阵：
        | SoF | AoF | 信号类型           |
        |-----|-----|-------------------|
        | >0  | >0  | 主力抢筹（加速流入）|
        | >0  | <0  | 稳定流入（减速）    |
        | <0  | <0  | 恐慌抛售（加速流出）|
        | <0  | >0  | 砸盘减缓（减速流出）|
        | ≈0  | ≈0  | 中性震荡           |
        """
        
        # 归一化处理（将绝对值转为相对强度）
        if recent_inflows:
            max_abs_flow = max(abs(x) for x in recent_inflows) + 1e-6
            norm_speed = speed / max_abs_flow
            norm_acc = acceleration / (max_abs_flow + 1e-6)
        else:
            norm_speed = 0.0
            norm_acc = 0.0
        
        # 信号强度计算（综合速度和加速度的绝对值）
        strength = min(1.0, (abs(norm_speed) + abs(norm_acc)) / 2)
        
        # 阈值判断（可配置化）
        speed_threshold = 0.1  # 速度阈值
        acc_threshold = 0.05   # 加速度阈值
        
        if speed > speed_threshold and acceleration > acc_threshold:
            return FlowSignalType.AGGRESSIVE_BUYING, strength * 1.2  # 抢筹信号加权
        elif speed > speed_threshold and acceleration <= -acc_threshold:
            return FlowSignalType.STEADY_INFLOW, strength
        elif speed < -speed_threshold and acceleration < -acc_threshold:
            return FlowSignalType.PANIC_SELLING, strength * 1.3  # 恐慌信号高权重
        elif speed < -speed_threshold and acceleration >= acc_threshold:
            return FlowSignalType.SELLING_PRESSURE, strength
        else:
            return FlowSignalType.NEUTRAL, strength * 0.5
    
    async def batch_analyze_sectors(
        self,
        sector_codes: List[str]
    ) -> Dict[str, FlowVelocityMetrics]:
        """
        批量分析多个板块的资金流速
        
        :param sector_codes: 板块代码列表
        :return: {sector_code: FlowVelocityMetrics} 字典
        """
        results = {}
        
        for code in sector_codes:
            metrics = await self.calculate_velocity(code)
            results[code] = metrics
            
        return results
    
    async def get_aggressive_sectors(
        self,
        top_n: int = 10
    ) -> List[Tuple[str, FlowVelocityMetrics]]:
        """
        获取当前"主力突击"信号最强的Top N板块
        
        筛选条件：
        1. signal_type == AGGRESSIVE_BUYING（主力抢筹）
        2. 按 signal_strength 降序排列
        
        :param top_n: 返回数量
        :return: [(sector_code, metrics), ...] 排序列表
        """
        # TODO: 可优化为从Redis批量获取所有活跃板块的key
        # 这里简化实现，需要外部传入sector_codes或维护一个注册表
        
        aggressive_sectors = []
        
        # 示例：从已知板块列表中筛选
        known_sectors = [
            "BK0425",  # 白酒
            "BK0473",  # 新能源汽车
            "BK0486",  # 人工智能
            # ... 更多板块代码
        ]
        
        for code in known_sectors:
            metrics = await self.calculate_velocity(code)
            
            if metrics.signal_type == FlowSignalType.AGGRESSIVE_BUYING:
                aggressive_sectors.append((code, metrics))
                
        # 按信号强度降序排列
        aggressive_sectors.sort(key=lambda x: x[1].signal_strength, reverse=True)
        
        return aggressive_sectors[:top_n]


# 便捷函数：实时计算单板块流速
async def get_sector_flow_velocity(sector_code: str) -> Dict[str, Any]:
    """获取板块资金流速的API友好格式输出"""
    analyzer = FundFlowVelocityAnalyzer()
    metrics = await analyzer.calculate_velocity(sector_code)
    
    return {
        "sector_code": metrics.sector_code,
        "timestamp": metrics.timestamp.isoformat(),
        "cumulative_net_inflow": metrics.cumulative_net_inflow,
        "speed_of_flow": metrics.speed_of_flow,
        "acceleration_of_flow": metrics.acceleration_of_flow,
        "signal_type": metrics.signal_type.value,
        "signal_strength": round(metrics.signal_strength, 4),
        "flow_momentum": round(metrics.flow_momentum, 4),
        "volatility_index": round(metrics.volatility_index, 4),
        "interpretation": _interpret_signal(metrics),
    }


def _interpret_signal(metrics: FlowVelocityMetrics) -> str:
    """生成人类可读的信号解读"""
    interpretations = {
        FlowSignalType.AGGRESSIVE_BUYING: (
            f"主力抢筹信号！"
            f"资金流速{metrics.speed_of_flow:.1f}万/分钟，"
            f"正在加速（加速度{metrics.acceleration_of_flow:.2f}），"
            f"建议关注该板块的龙头个股。"
        ),
        FlowSignalType.STEADY_INFLOW: (
            f"稳定流入中。"
            f"资金持续进场但流速放缓（{metrics.speed_of_flow:.1f}万/分钟），"
            f"需观察后续是否重新加速。"
        ),
        FlowSignalType.SELLING_PRESSURE: (
            f"有资金流出迹象。"
            f"净流出{abs(metrics.speed_of_flow):.1f}万/分钟，"
            f"但抛压有所减弱（加速度{metrics.acceleration_of_flow:.2f}>0）。"
        ),
        FlowSignalType.PANIC_SELLING: (
            f"恐慌性抛售！"
            f"资金加速逃离（流速{metrics.speed_of_flow:.1f}万/分钟，"
            f"加速度{metrics.acceleration_of_flow:.2f}），"
            f"高风险警告！"
        ),
        FlowSignalType.NEUTRAL: (
            f"中性震荡。"
            f"资金进出平衡（流速接近0），"
            f"等待方向选择。"
        ),
    }
    
    return interpretations.get(metrics.signal_type, "未知状态")


__all__ = [
    'FundFlowVelocityAnalyzer',
    'FlowVelocityMetrics',
    'FlowSignalType',
    'get_sector_flow_velocity',
]
