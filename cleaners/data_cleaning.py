"""
数据清洗引擎 - 复权、异常值、缺失值处理
确保入库数据的质量和一致性

核心功能：
1. 复权对齐（前复权/后复权）- 解决分红送转导致的价格跳变
2. 异常值检测与修正 - 涨跌停、停牌、退市等极端情况
3. 缺失值智能填充 - 基于业务规则的默认值策略
4. 数据一致性校验 - OHLC逻辑性、成交量合理性
"""

import numpy as np
import pandas as pd
import copy
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, date, timedelta
from dataclasses import dataclass

from loguru import logger

from schemas.data_contracts import (
    StockKlineItem, StockStatus, AdjustType,
    get_default_value
)


@dataclass
class CleaningRule:
    """数据清洗规则定义"""
    field_name: str
    rule_type: str  # range/enum/null_check/custom
    params: Dict[str, Any]
    action: str     # fill_default/remove/warn/correct


class PriceAdjuster:
    """
    价格复权处理器
    
    问题背景：
    - 股票分红、送股、配股会导致价格出现"跳空缺口"
    - 例如：10送10后，股价理论上应减半，但K线图显示为断崖式下跌
    - 不进行复权，技术指标计算会产生严重偏差
    
    解决方案：
    - 前复权：保持当前价格不变，历史价格按比例下调（最常用）
    - 后复权：保持历史价格不变，当前价格按比例上调（适合看长期收益）
    
    算法：
    adj_factor = (原收盘价 + 配股价×配股比例) / (1 + 送股比例 + 配股比例)
    """
    
    def __init__(self):
        self.adj_factors_cache = {}  # 缓存复权因子，避免重复计算
    
    def calculate_adj_factor(
        self,
        ex_date: date,
        close_price: float,
        dividend_per_share: float = 0,
        bonus_ratio: float = 0,      # 每10股送转股数 / 10
        rights_issue_price: float = 0,
        rights_issue_ratio: float = 0
    ) -> float:
        """
        计算单次除权除息的复权因子
        
        :param ex_date: 除权除息日
        :param close_price: 除权日收盘价
        :param dividend_per_share: 每股分红(元)
        :param bonus_ratio: 送转比例（如10送10则为1.0）
        :param rights_issue_price: 配股价
        :param rights_issue_ratio: 配股比例
        
        公式：
            复权因子 = (收盘价 - 每股红利 + 配股价 × 配股比例) 
                     / (1 + 送转比例 + 配股比例)
        """
        if bonus_ratio == 0 and dividend_per_share == 0:
            return 1.0  # 无需复权
            
        denominator = 1 + bonus_ratio + rights_issue_ratio
        if denominator == 0:
            return 1.0
            
        numerator = (
            close_price 
            - dividend_per_share 
            + rights_issue_price * rights_issue_ratio
        )
        
        adj_factor = numerator / denominator
        
        logger.debug(
            f"[{ex_date}] 计算复权因子: "
            f"收盘={close_price}, 分红={dividend_per_share}, "
            f"送转={bonus_ratio:.2f}, 因子={adj_factor:.6f}"
        )
        
        return adj_factor
    
    def adjust_forward(
        self,
        kline_data: List[Dict],
        ex_events: Optional[List[Dict]] = None
    ) -> List[Dict]:
        """
        执行前复权处理
        
        :param kline_data: K线数据列表（按时间升序）
        :param ex_events: 除权除息事件列表（可选）
        :return: 复权后的K线数据
        """
        if not kline_data:
            return []
            
        adjusted_data = []
        cumulative_factor = 1.0  # 累计复权因子
        
        for record in kline_data:
            trade_date = datetime.strptime(
                record['timestamp'][:10], '%Y-%m-%d'
            ).date()
            
            # 检查是否有除权事件
            current_factor = 1.0
            if ex_events:
                for event in ex_events:
                    if event['ex_date'] == trade_date:
                        current_factor = self.calculate_adj_factor(
                            ex_date=trade_date,
                            close_price=record['close_price'],
                            **event
                        )
                        break
            
            # 更新累计因子（前复权：后续所有历史数据都要乘以该因子）
            if current_factor != 1.0:
                cumulative_factor *= current_factor
            
            # 应用复权因子到OHLCV
            adjusted_record = record.copy()
            if cumulative_factor != 1.0:
                for price_field in ['open_price', 'high_price', 'low_price', 'close_price']:
                    if adjusted_record.get(price_field):
                        adjusted_record[price_field] = round(
                            adjusted_record[price_field] * cumulative_factor, 2
                        )
                
                # 成交额也需要调整（因为价格变了）
                if adjusted_record.get('turnover'):
                    adjusted_record['turnover'] = round(
                        adjusted_record['turnover'] * cumulative_factor, 2
                    )
            
            adjusted_record['adj_factor'] = round(cumulative_factor, 6)
            adjusted_record['adjust_type'] = AdjustType.FORWARD.value
            
            adjusted_data.append(adjusted_record)
        
        logger.info(f"前复权完成: {len(adjusted_data)}条记录")
        return adjusted_data
    
    def adjust_backward(self, kline_data: List[Dict]) -> List[Dict]:
        """执行后复权处理（保持历史价格不变）"""
        # 后复权逻辑与前复权相反，此处简化实现
        # 实际项目中建议使用专业库如akshare的复权功能
        logger.warning("后复权功能待完善，建议集成akshare/tushare")
        return kline_data


class OutlierHandler:
    """
    异常值检测与处理器
    
    检测规则：
    1. 价格合理性：OHLC必须满足 Low ≤ Open,Close ≤ High
    2. 涨跌幅限制：A股±10%（ST股±5%），创业板/科创板±20%
    3. 成交量异常：突然放大或缩小超过阈值
    4. 连续停牌：连续多日无交易数据
    5. 数据重复：同一股票同一天多条记录
    """
    
    # A股涨跌幅限制
    PRICE_LIMITS = {
        "normal": 0.10,      # 普通股票 ±10%
        "st": 0.05,          # ST股票 ±5%
        "gem_star": 0.20,    # 创业板/科创板 ±20%
        "ipo_first_day": 2.44,  # 新股首日无涨跌幅限制（最高44%）
    }
    
    # 成交量异常阈值（相对前N日均量的倍数）
    VOLUME_ANOMALY_THRESHOLD = {
        "spike": 5.0,    # 放量超过5倍视为异常
        "drop": 0.1,     # 缩量至10%以下视为异常
    }
    
    def __init__(self):
        self.anomalies_detected = []
        self.corrections_applied = []
    
    def detect_and_handle(
        self,
        data: List[Dict],
        auto_correct: bool = True
    ) -> List[Dict]:
        """
        统一入口：执行完整的异常检测与处理流程
        
        :param data: 待检测数据
        :param auto_correct: 是否自动修正可修复的异常
        :return: 清洗后的数据
        """
        cleaned_data = []
        
        for idx, record in enumerate(data):
            anomalies = self._check_single_record(record, idx, data)
            
            if anomalies:
                self.anomalies_detected.extend(anomalies)
                
                if auto_correct:
                    corrected = self._apply_corrections(record, anomalies)
                    self.corrections_applied.append({
                        "index": idx,
                        "stock_code": record.get('stock_code'),
                        "anomalies": [a['type'] for a in anomalies],
                    })
                    cleaned_data.append(corrected)
                else:
                    # 仅标记，不修改原始数据
                    record['_anomaly_flags'] = [a['type'] for a in anomalies]
                    cleaned_data.append(record)
            else:
                cleaned_data.append(record)
        
        logger.info(
            f"异常检测完成: 总{len(data)}条, "
            f"发现{len(self.anomalies_detected)}处异常, "
            f"修正{len(self.corrections_applied)}处"
        )
        
        return cleaned_data
    
    def _check_single_record(
        self,
        record: Dict,
        index: int,
        all_data: List[Dict]
    ) -> List[Dict]:
        """检查单条记录的所有规则"""
        anomalies = []
        
        try:
            # 规则1: OHLC逻辑性校验
            ohlc_anomaly = self._check_ohlc_logic(record)
            if ohlc_anomaly:
                anomalies.append(ohlc_anomaly)
            
            # 规则2: 涨跌幅限制校验
            limit_anomaly = self._check_price_limit(record)
            if limit_anomaly:
                anomalies.append(limit_anomaly)
            
            # 规则3: 成交量异常检测（需要前后文）
            volume_anomaly = self._check_volume_anomaly(record, index, all_data)
            if volume_anomaly:
                anomalies.append(volume_anomaly)
                
        except Exception as e:
            logger.error(f"记录{index}检测失败: {str(e)}")
            anomalies.append({
                "type": "detection_error",
                "message": str(e),
                "severity": "warning"
            })
        
        return anomalies
    
    def _check_ohlc_logic(self, record: Dict) -> Optional[Dict]:
        """规则1: OHLC价格逻辑性"""
        high = record.get('high_price', 0)
        low = record.get('low_price', 0)
        open_p = record.get('open_price', 0)
        close = record.get('close_price', 0)
        
        issues = []
        
        if high < low:
            issues.append(f"最高价({high}) < 最低价({low})")
        
        if not (low <= open_p <= high):
            issues.append(f"开盘价({open_p})超出高低价范围[{low}-{high}]")
            
        if not (low <= close <= high):
            issues.append(f"收盘价({close})超出高低价范围[{low}-{high}]")
        
        if issues:
            return {
                "type": "ohlc_invalid",
                "message": "; ".join(issues),
                "severity": "error",
                "auto_fixable": True
            }
        
        return None
    
    def _check_price_limit(self, record: Dict) -> Optional[Dict]:
        """规则2: 涨跌幅限制校验"""
        change_pct = record.get('change_pct')
        prev_close = record.get('prev_close', 0)
        
        if change_pct is None or prev_close == 0:
            return None
        
        abs_change = abs(change_pct)
        
        # 判断是否ST（简单判断：股票代码包含ST标记）
        stock_name = record.get('stock_name', '')
        is_st = 'ST' in stock_name.upper()
        
        # 判断是否创业板/科创板（688xxx=科创板，300xxx=创业板）
        code = record.get('stock_code', '')
        is_gem_star = code.startswith(('300', '688'))
        
        # 选择适用的涨跌幅限制
        if is_st:
            limit = self.PRICE_LIMITS["st"]
        elif is_gem_star:
            limit = self.PRICE_LIMITS["gem_star"]
        else:
            limit = self.PRICE_LIMITS["normal"]
        
        if abs_change > limit and abs_change < 0.50:  # 排除新股首日
            return {
                "type": "price_limit_exceeded",
                "message": (
                    f"涨跌幅{change_pct:.2f}%超过限制{limit*100:.0f}%"
                    f"{'(ST)' if is_st else ''}{'(创业板/科创板)' if is_gem_star else ''}"
                ),
                "severity": "warning",  # 可能是数据错误，也可能是真实涨停/跌停
                "auto_fixable": False,
            }
        
        return None
    
    def _check_volume_anomaly(
        self,
        record: Dict,
        index: int,
        all_data: List[Dict]
    ) -> Optional[Dict]:
        """规则3: 成交量异常检测"""
        if index < 5:  # 前5条记录没有足够的历史数据做对比
            return None
        
        current_volume = record.get('volume', 0)
        stock_code = record.get('stock_code', '')
        
        # 计算前5日平均成交量
        recent_volumes = [
            all_data[i].get('volume', 0)
            for i in range(max(0, index-5), index)
            if all_data[i].get('stock_code') == stock_code
        ]
        
        if not recent_volumes:
            return None
        
        avg_volume = np.mean(recent_volumes)
        
        if avg_volume > 0:
            ratio = current_volume / avg_volume
            
            if ratio > self.VOLUME_ANOMALY_THRESHOLD["spike"]:
                return {
                    "type": "volume_spike",
                    "message": (
                        f"成交量突增{ratio:.1f}倍 "
                        f"(当前:{current_volume}, 均:{avg_volume:.0f})"
                    ),
                    "severity": "info",  # 可能是大资金进场，不一定是错误
                    "auto_fixable": False,
                }
            elif ratio < self.VOLUME_ANOMALY_THRESHOLD["drop"]:
                return {
                    "type": "volume_drop",
                    "message": (
                        f"成交量骤降至{ratio*100:.1f}% "
                        f"(当前:{current_volume}, 均:{avg_volume:.0f})"
                    ),
                    "severity": "info",
                    "auto_fixable": False,
                }
        
        return None
    
    def _apply_corrections(
        self,
        record: Dict,
        anomalies: List[Dict]
    ) -> Dict:
        """应用自动修正规则"""
        corrected = record.copy()
        
        for anomaly in anomalies:
            if anomaly.get("auto_fixable"):
                if anomaly["type"] == "ohlc_invalid":
                    # OHLC逻辑错误：强制修正为合理范围
                    prices = [
                        corrected.get('open_price', 0),
                        corrected.get('high_price', 0),
                        corrected.get('low_price', 0),
                        corrected.get('close_price', 0),
                    ]
                    
                    valid_prices = [p for p in prices if p > 0]
                    if valid_prices:
                        min_p, max_p = min(valid_prices), max(valid_prices)
                        
                        corrected['low_price'] = min_p
                        corrected['high_price'] = max_p
                        
                        # 将超出范围的Open/Close拉回边界
                        if corrected['open_price'] < min_p or corrected['open_price'] > max_p:
                            corrected['open_price'] = np.mean(valid_prices)
                        if corrected['close_price'] < min_p or corrected['close_price'] > max_p:
                            corrected['close_price'] = np.mean(valid_prices)
                        
                        corrected['_corrected_ohlc'] = True
        
        return corrected
    
    def generate_report(self) -> Dict:
        """生成异常检测报告"""
        from collections import Counter
        
        type_counts = Counter(a['type'] for a in self.anomalies_detected)
        severity_counts = Counter(a['severity'] for a in self.anomalies_detected)
        
        return {
            "total_records_checked": len(self.anomalies_detected),
            "anomalies_by_type": dict(type_counts),
            "by_severity": dict(severity_counts),
            "corrections_applied": len(self.corrections_applied),
            "sample_anomalies": self.anomalies_detected[:10],  # 返回前10个示例
        }


class MissingValueHandler:
    """
    缺失值处理器
    
    填充策略：
    1. 数值型字段：
       - 正常交易股票 → 0 或均值填充
       - 停牌/退市股票 → None（避免误导分析）
    2. 时间戳字段 → 使用相邻记录插值
    3. 分类字段 → 使用众数或"未知"
    """
    
    @staticmethod
    def fill_numeric(
        series: pd.Series,
        strategy: str = "zero",
        default_value: float = None
    ) -> pd.Series:
        """
        数值型缺失值填充
        
        :param series: Pandas Series
        :param strategy: zero/mean/median/forward_fill/backward_fill/default
        :param default_value: 自定义默认值
        """
        if strategy == "zero":
            return series.fillna(0)
        elif strategy == "mean":
            return series.fillna(series.mean())
        elif strategy == "median":
            return series.fillna(series.median())
        elif strategy == "forward_fill":
            return series.ffill()
        elif strategy == "backward_fill":
            return series.bfill()
        elif strategy == "default" and default_value is not None:
            return series.fillna(default_value)
        else:
            return series
    
    @staticmethod
    def fill_by_status(
        records: List[Dict],
        field_name: str
    ) -> List[Dict]:
        """
        根据股票状态智能填充缺失值
        
        :param records: K线记录列表
        :param field_name: 字段名
        """
        filled_records = []
        
        for record in copy.deepcopy(records):
            status = record.get('status', StockStatus.NORMAL)
            
            if record.get(field_name) is None:
                default_val = get_default_value(field_name, status)
                record[field_name] = default_val
                record[f'{field_name}_filled'] = True  # 标记为填充值
            
            filled_records.append(record)
        
        return filled_records


__all__ = [
    'PriceAdjuster',
    'OutlierHandler',
    'MissingValueHandler',
    'CleaningRule',
]
