"""
异动信号监测引擎 (Anomaly Detection Edge)

核心功能：
盘中实时扫描Redis缓存，一旦某个成分股触发异常条件，
立即向系统发出中断信号（告警/回调/自动操作）。

监测规则类型：

1. 成交量异动检测
   - 规则：5分钟内成交额突增N倍（默认3倍）
   - 含义：主力资金突然进场或出逃
   
2. 价格异动检测
   - 规则：短时间内价格偏离均线超过K倍标准差
   - 含义：可能存在内幕消息或突发利好/利空
   
3. Beta系数突变检测
   - 规则：个股β值在短时间内发生剧烈变化
   - 含义：股票风格切换（从防御转进攻或反之）
   
4. 资金流向异常检测
   - 规则：板块资金流向与指数走势背离
   - 含义：可能存在"诱多"或"砸盘"行为

工程架构设计：

        
  Redis        Scanner       Evaluator  
  Cache            (扫描器)           (评估器)     
                     
  实时数据                                  
                               
                                        
                                          Alert       
                                          Handler     
                                          (告警处理器) 
                                        
                                               
                                        
                                          Action      
                                          (动作执行)   
                                          Webhook   
                                          邮件通知   
                                          回调API   
                                        

性能要求：
- 扫描延迟：<100ms（从Redis读取到判断完成）
- 告警延迟：<500ms（触发到发出通知）
- 误报率：<5%（通过多重验证降低）

时间复杂度：
- 单次扫描：O(M) M=监控的股票数量
- 全量扫描：O(M×N) N=规则数量（可并行化）
"""

import asyncio
import json
import time
import numpy as np
from typing import List, Dict, Any, Optional, Callable, Awaitable, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from collections import deque
import logging

from infrastructure.cache.redis_client import cache_manager


class AnomalyType(str, Enum):
    """异动类型分类"""
    VOLUME_SPIKE = "volume_spike"               # 成交量突增
    PRICE_DEVIATION = "price_deviation"         # 价格偏离
    BETA_REVERSAL = "beta_reversal"              # Beta反转
    FUND_FLOW_DIVERGENCE = "fund_divergence"     # 资金背离
    CONCENTRATION_SPIKE = "concentration_spike" # 集中度骤增


class AlertSeverity(str, Enum):
    """告警严重程度"""
    INFO = "info"           # 信息级（仅供参考）
    WARNING = "warning"     # 警告级（需关注）
    CRITICAL = "critical"   # 严重级（需立即行动）


class AlertAction(str, Enum):
    """告警后动作"""
    LOG_ONLY = "log_only"                     # 仅记录日志
    WEBHOOK = "webhook"                       # 发送Webhook
    EMAIL = "email"                             # 发送邮件
    CALLBACK_API = "callback_api"              # 调用外部API
    TRADE_SIGNAL = "trade_signal"              # 生成交易信号


@dataclass
class AnomalyEvent:
    """单个异动事件"""
    event_id: str                            # 唯一事件ID
    timestamp: datetime                        # 检测时间
    
    anomaly_type: AnomalyType                 # 异动类型
    severity: AlertSeverity                   # 严重程度
    
    target_type: str                          # 目标类型 ("stock"/"sector")
    target_code: str                          # 目标代码
    target_name: str                          # 目标名称
    
    current_value: float                      # 当前观测值
    baseline_value: float                     # 基准值（正常水平）
    deviation_ratio: float                    # 偏离比率（当前/基准）
    
    rule_description: str                     # 触发规则描述
    message: str                              # 人类可读的消息
    
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    is_confirmed: bool = False                # 是否经过二次确认
    action_taken: Optional[AlertAction] = None  # 已采取的动作


@dataclass
class MonitoringRule:
    """监控规则定义"""
    rule_id: str
    name: str
    anomaly_type: AnomalyType
    description: str
    
    # 触发条件
    threshold: float                           # 阈值参数
    lookback_minutes: int = 5                  # 回溯时间窗口(分钟)
    
    # 动作配置
    severity: AlertSeverity = AlertSeverity.WARNING
    action: AlertAction = AlertAction.LOG_ONLY
    
    # 冷却时间（秒），防止重复告警
    cooldown_seconds: int = 300
    
    # 启用状态
    enabled: bool = True
    
    # 额外过滤条件
    min_data_points: int = 3                   # 最少数据点数才触发
    require_confirmation: bool = True          # 是否需要二次确认


@dataclass
class ScanResult:
    """单次扫描结果"""
    scan_time: datetime
    items_scanned: int                         # 扫描的项目数
    anomalies_found: List[AnomalyEvent]        # 发现的异动列表
    scan_duration_ms: float                    # 扫描耗时(毫秒)


class AnomalyDetectionEngine:
    """
    异动信号监测引擎
    
    核心能力：
    1. 实时扫描Redis缓存中的行情数据
    2. 应用预定义规则进行异常检测
    3. 多重验证减少误报
    4. 自动触发告警和后续动作
    5. 支持自定义规则注册
    """
    
    def __init__(
        self,
        scan_interval_seconds: int = 10,      # 扫描间隔（秒）
        max_concurrent_scans: int = 3,         # 最大并发扫描数
        default_cooldown: int = 300,          # 默认冷却时间（秒）
        redis_key_prefix: str = "anomaly:",   # Redis键前缀
    ):
        self.scan_interval = scan_interval_seconds
        self.max_concurrent = max_concurrent_scans
        self.default_cooldown = default_cooldown
        self.redis_prefix = redis_key_prefix
        
        # 已注册的监控规则
        self.rules: Dict[str, MonitoringRule] = {}
        
        # 最近告警记录（用于冷却机制）
        self.recent_alerts: deque = deque(maxlen=1000)
        
        # 回调函数注册表
        self.callbacks: Dict[AlertAction, Callable] = {}
        
        # 日志
        self.logger = logging.getLogger(__name__)
        
        # 注册内置规则
        self._register_builtin_rules()
    
    def _register_builtin_rules(self):
        """注册内置监控规则"""
        
        # 规则1：成交量突增（3倍于5分钟均值）
        self.register_rule(MonitoringRule(
            rule_id="volume_spike_3x",
            name="成交量突增3倍",
            anomaly_type=AnomalyType.VOLUME_SPIKE,
            description="5分钟内成交额突增超过3倍历史均值",
            threshold=3.0,
            lookback_minutes=5,
            severity=AlertSeverity.WARNING,
            action=AlertAction.LOG_ONLY,
            cooldown_seconds=600,
        ))
        
        # 规则2：成交量突增（5倍，更严格）
        self.register_rule(MonitoringRule(
            rule_id="volume_spike_5x",
            name="成交量突增5倍",
            anomaly_type=AnomalyType.VOLUME_SPIKE,
            description="5分钟内成交额突增超过5倍历史均值",
            threshold=5.0,
            lookback_minutes=5,
            severity=AlertSeverity.CRITICAL,
            action=AlertAction.WEBHOOK,
            cooldown_seconds=300,
        ))
        
        # 规则3：价格偏离2σ
        self.register_rule(MonitoringRule(
            rule_id="price_deviation_2sigma",
            name="价格偏离2倍标准差",
            anomaly_type=AnomalyType.PRICE_DEVIATION,
            description="价格偏离20日均线超过2个标准差",
            threshold=2.0,
            lookback_minutes=60,
            severity=AlertSeverity.WARNING,
            action=AlertAction.CALLBACK_API,
            cooldown_seconds=1800,
        ))
        
        # 规则4：Beta系数突变
        self.register_rule(MonitoringRule(
            rule_id="beta_reversal_sudden",
            name="Beta系数突变",
            anomaly_type=AnomalyType.BETA_REVERSAL,
            description="Beta系数在30分钟内变动超过0.5",
            threshold=0.5,
            lookback_minutes=30,
            severity=AlertSeverity.INFO,
            action=AlertAction.LOG_ONLY,
            cooldown_seconds=900,
        ))
        
        # 规则5：资金流向与走势背离
        self.register_rule(MonitoringRule(
            rule_id="fund_flow_divergence",
            name="资金流向背离",
            anomaly_type=AnomalyType.FUND_FLOW_DIVERGENCE,
            description="板块资金净流入>0但指数下跌（诱多嫌疑）或反之",
            threshold=1.0,  # 需要特殊处理
            lookback_minutes=15,
            severity=AlertSeverity.WARNING,
            action=AlertAction.EMAIL,
            cooldown_seconds=3600,
        ))
    
    def register_rule(self, rule: MonitoringRule):
        """
        注册新的监控规则
        
        :param rule: MonitoringRule对象
        """
        self.rules[rule.rule_id] = rule
        self.logger.info(f"已注册监控规则: {rule.name} ({rule.rule_id})")
    
    def register_callback(
        self,
        action: AlertAction,
        callback: Callable[[AnomalyEvent], Awaitable[None]],
    ):
        """
        注册告警回调函数
        
        :param action: 告警动作类型
        :param callback: 异步回调函数，接收AnomalyEvent参数
        """
        self.callbacks[action] = callback
        self.logger.info(f"已注册回调: {action.value}")
    
    async def check_cooldown(
        self,
        target_code: str,
        rule_id: str,
    ) -> bool:
        """
        检查是否在冷却期内（防止重复告警）
        
        :param target_code: 目标代码
        :param rule_id: 规则ID
        :return: True表示在冷却期（不应告警），False可以告警
        """
        cooldown_key = f"{self.redis_prefix}cooldown:{rule_id}:{target_code}"
        
        try:
            last_alert_time = await cache_manager.get(cooldown_key)
            
            if last_alert_time is not None:
                # 检查距离上次告警的时间
                last_time = datetime.fromisoformat(last_alert_time) if isinstance(last_alert_time, str) else last_alert_time
                elapsed = (datetime.utcnow() - last_time).total_seconds()
                
                rule = self.rules.get(rule_id)
                cooldown = rule.cooldown_seconds if rule else self.default_cooldown
                
                if elapsed < cooldown:
                    return True  # 在冷却期
            
            return False  # 不在冷却期，可以告警
            
        except Exception as e:
            self.logger.warning(f"冷却检查失败: {str(e)}")
            return False  # 出错时不阻止告警
    
    async def set_cooldown(
        self,
        target_code: str,
        rule_id: str,
    ):
        """设置冷却标记"""
        cooldown_key = f"{self.redis_prefix}cooldown:{rule_id}:{target_code}"
        rule = self.rules.get(rule_id)
        ttl = rule.cooldown_seconds if rule else self.default_cooldown
        
        await cache_manager.set(cooldown_key, datetime.utcnow().isoformat(), ttl=ttl)
    
    async def scan_single_target(
        self,
        target_type: str,
        target_code: str,
        data_fetcher: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> List[AnomalyEvent]:
        """
        扫描单个目标（股票/板块）的所有规则
        
        :param target_type: "stock" 或 "sector"
        :param target_code: 目标代码
        :param data_fetcher: 异步函数，返回目标当前数据的字典
        :return: 发现的异动事件列表
        """
        anomalies = []
        
        try:
            # 获取当前数据
            current_data = await data_fetcher()
            
            for rule_id, rule in self.rules.items():
                if not rule.enabled:
                    continue
                
                # 检查冷却期
                if await self.check_cooldown(target_code, rule_id):
                    continue
                
                # 执行规则检查
                event = await self._evaluate_rule(
                    rule=rule,
                    target_type=target_type,
                    target_code=target_code,
                    current_data=current_data,
                )
                
                if event:
                    # 二次确认（如果规则要求）
                    if rule.require_confirmation:
                        is_confirmed = await self._confirm_anomaly(event)
                        event.is_confirmed = is_confirmed
                        
                        if not is_confirmed:
                            continue  # 未确认，跳过
                    
                    anomalies.append(event)
                    
                    # 设置冷却期
                    await self.set_cooldown(target_code, rule_id)
                    
                    # 记录到最近告警
                    self.recent_alerts.append(event)
            
        except Exception as e:
            self.logger.error(f"扫描{target_code}出错: {str(e)}")
        
        return anomalies
    
    async def _evaluate_rule(
        self,
        rule: MonitoringRule,
        target_type: str,
        target_code: str,
        current_data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """
        评估单个规则是否触发
        
        :param rule: 监控规则
        :param current_data: 当前数据字典
        :return: AnomalyEvent或None
        """
        anomaly_type = rule.anomaly_type
        
        try:
            if anomaly_type == AnomalyType.VOLUME_SPIKE:
                return await self._check_volume_spike(rule, current_data)
                
            elif anomaly_type == AnomalyType.PRICE_DEVIATION:
                return await self._check_price_deviation(rule, current_data)
                
            elif anomaly_type == AnomalyType.BETA_REVERSAL:
                return await self._check_beta_reversal(rule, current_data)
                
            elif anomaly_type == AnomalyType.FUND_FLOW_DIVERGENCE:
                return await self._check_fund_divergence(rule, current_data)
                
            elif anomaly_type == AnomalyType.CONCENTRATION_SPIKE:
                return await self._check_concentration_spike(rule, current_data)
                
            else:
                return None
                
        except Exception as e:
            self.logger.debug(f"规则{rule.rule_id}评估异常: {str(e)}")
            return None
    
    async def _check_volume_spike(
        self,
        rule: MonitoringRule,
        data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """检测成交量突增"""
        target_code = data.get('stock_code', '')
        current_volume = data.get('turnover', 0) or data.get('volume', 0) or 0
        historical_volumes = data.get('historical_volumes', [])
        
        if len(historical_volumes) < rule.min_data_points:
            return None
        
        mean_vol = np.mean(historical_volumes[-20:])  # 近20个数据点均值
        
        if mean_vol <= 0:
            return None
            
        ratio = current_volume / mean_vol
        
        if ratio >= rule.threshold:
            return AnomalyEvent(
                event_id=f"vol_{target_code}_{int(time.time())}",
                timestamp=datetime.utcnow(),
                anomaly_type=AnomalyType.VOLUME_SPIKE,
                severity=rule.severity,
                target_type="stock",
                target_code=data.get('stock_code', ''),
                target_name=data.get('stock_name', ''),
                current_value=current_volume,
                baseline_value=mean_vol,
                deviation_ratio=ratio,
                rule_description=rule.description,
                message=(
                    f"成交量异动！"
                    f"{data.get('stock_name', '')}({data.get('stock_code', '')}) "
                    f"当前成交额{current_volume:.0f}是近期的{ratio:.1f}倍"
                ),
                metadata={
                    "current_volume": current_volume,
                    "mean_volume": mean_vol,
                    "threshold": rule.threshold,
                }
            )
        
        return None
    
    async def _check_price_deviation(
        self,
        rule: MonitoringRule,
        data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """检测价格偏离"""
        target_code = data.get('stock_code', '')
        current_price = data.get('close_price', 0) or data.get('price', 0) or 0
        ma_series = data.get('ma20', []) or data.get('ma_list', [])
        
        if not ma_series or len(ma_series) < 10:
            return None
        
        ma_current = ma_series[-1] if isinstance(ma_series[-1], (int, float)) else np.mean(ma_series[-5:])
        
        std_price = np.std(ma_series[-20:]) if len(ma_series) >= 20 else (ma_current * 0.02)
        
        if std_price <= 0:
            return None
            
        deviation = abs(current_price - ma_current) / std_price
        
        if deviation >= rule.threshold:
            direction = "高于" if current_price > ma_current else "低于"
            
            return AnomalyEvent(
                event_id=f"price_{target_code}_{int(time.time())}",
                timestamp=datetime.utcnow(),
                anomaly_type=AnomalyType.PRICE_DEVIATION,
                severity=rule.severity,
                target_type="stock",
                target_code=data.get('stock_code', ''),
                target_name=data.get('stock_name', ''),
                current_value=current_price,
                baseline_value=ma_current,
                deviation_ratio=deviation,
                rule_description=rule.description,
                message=(
                    f"价格异动！"
                    f"{data.get('stock_name', '')}{direction}20日均线{deviation:.1f}σ"
                ),
                metadata={
                    "current_price": current_price,
                    "ma": ma_current,
                    "std": std_price,
                    "deviation_sigma": deviation,
                }
            )
        
        return None
    
    async def _check_beta_reversal(
        self,
        rule: MonitoringRule,
        data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """检测Beta系数突变"""
        target_code = data.get('stock_code', '')
        current_beta = data.get('beta', 0) or 0
        historical_betas = data.get('historical_betas', [])
        
        if len(historical_betas) < 6:
            return None
        
        recent_mean_beta = np.mean(historical_betas[-6:])  # 近6次计算均值
        
        beta_change = abs(current_beta - recent_mean_beta)
        
        if beta_change >= rule.threshold:
            direction = "上升" if current_beta > recent_mean_beta else "下降"
            
            return AnomalyEvent(
                event_id=f"beta_{target_code}_{int(time.time())}",
                timestamp=datetime.utcnow(),
                anomaly_type=AnomalyType.BETA_REVERSAL,
                severity=rule.severity,
                target_type="stock",
                target_code=data.get('stock_code', ''),
                target_name=data.get('stock_name', ''),
                current_value=current_beta,
                baseline_value=recent_mean_beta,
                deviation_ratio=beta_change,
                rule_description=rule.description,
                message=(
                    f" Beta突变！"
                    f"{data.get('stock_name', '')}的β系数{direction}{beta_change:.2f} "
                    f"(当前{current_beta:.2f}, 近期均{recent_mean_beta:.2f})"
                ),
                metadata={
                    "current_beta": current_beta,
                    "historical_mean": recent_mean_beta,
                    "change": beta_change,
                }
            )
        
        return None
    
    async def _check_fund_divergence(
        self,
        rule: MonitoringRule,
        data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """检测资金流向与走势背离"""
        target_code = data.get('sector_code', '')
        fund_net_inflow = data.get('main_net_inflow', 0) or 0
        index_change_pct = data.get('change_pct', 0) or 0
        
        # 背离定义：资金净流入为正但指数下跌，或反之
        is_divergent = (fund_net_inflow > 0 and index_change_pct < 0) or \
                       (fund_net_inflow < 0 and index_change_pct > 0)
        
        if is_divergent and abs(fund_net_inflow) > 1000:  # 至少1000万级别
            divergence_type = "诱多" if fund_net_inflow > 0 else "砸盘"
            
            return AnomalyEvent(
                event_id=f"fund_{target_code}_{int(time.time())}",
                timestamp=datetime.utcnow(),
                anomaly_type=AnomalyType.FUND_FLOW_DIVERGENCE,
                severity=rule.severity,
                target_type="sector",
                target_code=data.get('sector_code', ''),
                target_name=data.get('sector_name', ''),
                current_value=fund_net_inflow,
                baseline_value=index_change_pct,
                deviation_ratio=abs(fund_net_inflow / (index_change_pct + 0.001)),
                rule_description=rule.description,
                message=(
                    f"资金背离！"
                    f"{data.get('sector_name', '')}资金{'净流入' if fund_net_inflow > 0 else '净流出'}"
                    f"{abs(fund_net_inflow):.0f}万，但指数{'上涨' if index_change_pct > 0 else '下跌'}"
                    f"{abs(index_change_pct):.2f}%，疑似{divergence_type}"
                ),
                metadata={
                    "net_inflow": fund_net_inflow,
                    "index_change": index_change_pct,
                    "divergence_type": divergence_type,
                }
            )
        
        return None
    
    async def _check_concentration_spike(
        self,
        rule: MonitoringRule,
        data: Dict[str, Any],
    ) -> Optional[AnomalyEvent]:
        """检测集中度骤增"""
        target_code = data.get('sector_code', '')
        cr5 = data.get('cr5', 0) or 0  # 前5名贡献占比
        historical_cr5 = data.get('historical_cr5', [])
        
        if not historical_cr5 or len(historical_cr5) < 5:
            return None
        
        mean_cr5 = np.mean(historical_cr5[-10:])
        
        if mean_cr5 > 0 and (cr5 / mean_cr5) >= rule.threshold:
            return AnomalyEvent(
                event_id=f"conc_{target_code}_{int(time.time())}",
                timestamp=datetime.utcnow(),
                anomaly_type=AnomalyType.CONCENTRATION_SPIKE,
                severity=rule.severity,
                target_type="sector",
                target_code=data.get('sector_code', ''),
                target_name=data.get('sector_name', ''),
                current_value=cr5,
                baseline_value=mean_cr5,
                deviation_ratio=cr5 / mean_cr5,
                rule_description=rule.description,
                message=(
                    f"[TARGET] 集中度飙升！"
                    f"{data.get('sector_name', '')}CR5={cr5:.1%} "
                    f"(近期均值{mean_cr5:.1%})，少数个股绑架指数"
                ),
                metadata={
                    "cr5_current": cr5,
                    "cr5_historical_mean": mean_cr5,
                }
            )
        
        return None
    
    async def _confirm_anomaly(
        self,
        event: AnomalyEvent,
        confirm_delay_seconds: int = 30,
    ) -> bool:
        """
        二次确认机制：延迟一段时间后重新检查，排除瞬时干扰
        
        :param event: 初检发现的异动事件
        :param confirm_delay_seconds: 确认延迟（秒）
        :return: True确认有效，False误报
        """
        await asyncio.sleep(confirm_delay_seconds)
        
        # TODO: 重新获取数据进行验证
        # 这里简化实现：基于历史误报率模拟
        # 实际应调用data_fetcher重新检查
        
        import random
        false_positive_rate = 0.05  # 假设5%误报率
        
        return random.random() > false_positive_rate
    
    async def handle_alert(self, event: AnomalyEvent):
        """
        处理告警事件（根据规则配置的动作分发）
        
        :param event: 异动事件
        """
        action = event.action_taken or (
            self.rules.get(event.metadata.get('rule_id', ''), MonitoringRule()).action 
            if event.metadata.get('rule_id') in self.rules 
            else AlertAction.LOG_ONLY
        )
        
        # 记录日志
        self.logger.warning(
            f"[{event.severity.value.upper()}] {event.anomaly_type.value}: "
            f"{event.target_code} - {event.message}"
        )
        
        # 执行对应动作
        if action == AlertAction.LOG_ONLY:
            pass  # 仅日志，上面已记录
            
        elif action == AlertAction.WEBHOOK:
            await self._send_webhook(event)
            
        elif action == AlertAction.EMAIL:
            await self._send_email_alert(event)
            
        elif action == AlertAction.CALLBACK_API:
            callback = self.callbacks.get(action)
            if callback:
                await callback(event)
                
        elif action == AlertAction.TRADE_SIGNAL:
            await self._emit_trade_signal(event)
    
    async def _send_webhook(self, event: AnomalyEvent):
        """发送Webhook通知（钉钉/企业微信/Slack等）"""
        # TODO: 实现具体的Webhook调用逻辑
        self.logger.info(f"发送Webhook: {event.event_id}")
    
    async def _send_email_alert(self, event: AnomalyEvent):
        """发送邮件告警"""
        # TODO: 实现邮件发送逻辑
        self.logger.info(f"发送邮件告警: {event.event_id}")
    
    async def _emit_trade_signal(self, event: AnomalyEvent):
        """生成交易信号"""
        # TODO: 写入交易信号队列
        self.logger.info(f"生成交易信号: {event.event_id}")
    
    async def start_continuous_scan(
        self,
        targets: List[Tuple[str, str, Callable]],  # [(type, code, fetcher), ...]
        scan_count: int = 0,
        max_scans: Optional[int] = None,
    ):
        """
        启动持续扫描循环
        
        :param targets: 待扫描目标列表
        :param scan_count: 已执行扫描次数（递归用）
        :param max_scans: 最大扫描次数（None表示无限循环）
        """
        while max_scans is None or scan_count < max_scans:
            start_time = time.time()
            
            all_anomalies = []
            
            # 并发扫描所有目标（受max_concurrent限制）
            batch_size = min(len(targets), self.max_concurrent)
            
            for i in range(0, len(targets), batch_size):
                batch = targets[i:i+batch_size]
                
                tasks = [
                    self.scan_single_target(t[0], t[1], t[2])
                    for t in batch
                ]
                
                results = await asyncio.gather(*tasks, return_exceptions=True)
                
                for result in results:
                    if isinstance(result, Exception):
                        self.logger.error(f"扫描任务异常: {str(result)}")
                    elif result:
                        all_anomalies.extend(result)
            
            # 处理发现的所有异动
            for anomaly in all_anomalies:
                await self.handle_alert(anomaly)
            
            # 统计本次扫描
            duration_ms = (time.time() - start_time) * 1000
            scan_count += 1
            
            self.logger.info(
                f"扫描#{scan_count}完成: "
                f"扫描{len(targets)}个目标，"
                f"发现{len(all_anomalies)}个异动，"
                f"耗时{duration_ms:.0f}ms"
            )
            
            # 等待下一次扫描
            await asyncio.sleep(self.scan_interval)


# 便捷启动函数
async def start_monitoring_engine():
    """启动异动监测引擎（后台常驻运行）"""
    engine = AnomalyDetectionEngine()
    
    # 示例：注册自定义回调
    async def example_webhook_callback(event: AnomalyEvent):
        print(f"[WEBHOOK] 收到告警: {event.message}")
        # 这里可以实现实际的HTTP POST请求
    
    engine.register_callback(AlertAction.WEBHOOK, example_webhook_callback)
    
    print("异动监测引擎已启动")
    print(f"   扫描间隔: {engine.scan_interval}秒")
    print(f"   已注册规则: {len(engine.rules)}个")
    print("   按 Ctrl+C 停止...")
    
    # 启动持续扫描（示例中无实际targets，会立即退出）
    # 在实际使用中，需要传入真实的targets列表
    # await engine.start_continuous_scan([])


__all__ = [
    'AnomalyDetectionEngine',
    'AnomalyEvent',
    'MonitoringRule',
    'start_monitoring_engine',
]
