"""
日期与时间工具函数集
"""

from datetime import datetime, date, timedelta
from typing import Optional, Tuple, Union
import pandas as pd


def get_latest_trade_date(
    reference_date: date = None,
) -> date:
    """
    获取最近的交易日（排除周末和节假日）
    
    :param reference_date: 参考日期，默认今天
    :return: 最近交易日
    """
    if reference_date is None:
        reference_date = date.today()
    
    # 简单实现：回退到最近的工作日（周一至周五）
    while True:
        if reference_date.weekday() < 5:  # 0=周一, 4=周五
            return reference_date
        reference_date -= timedelta(days=1)


def is_trading_time() -> bool:
    """判断当前是否在A股交易时间内"""
    now = datetime.now()
    
    # 工作日检查
    if now.weekday() >= 5:  # 周末
        return False
    
    # 时间范围检查：9:30-11:30, 13:00-15:00
    current_time = now.time()
    morning_start = datetime.strptime("09:30", "%H:%M").time()
    morning_end = datetime.strptime("11:35", "%H:%M").time()  # 多给5分钟缓冲
    afternoon_start = datetime.strptime("12:55", "%H:%M").time()  # 提前5分钟
    afternoon_end = datetime.strptime("15:05", "%H:%M").time()
    
    return (morning_start <= current_time <= morning_end or 
            afternoon_start <= current_time <= afternoon_end)


def parse_date_string(date_str: str, fmt: str = "%Y-%m-%d") -> date:
    """
    解析多种格式的日期字符串
    
    支持格式：
    - YYYY-MM-DD (2024-01-15)
    - YYYYMMDD (20240115)
    - YYYY/MM/DD (2024/01/15)
    - YYYY年MM月DD日 (2024年1月15日)
    """
    formats_to_try = [
        fmt,
        "%Y%m%d",
        "%Y/%m/%d",
        "%Y年%m月%d日",
        "%Y-%m-%d %H:%M:%S",
    ]
    
    for f in formats_to_try:
        try:
            return datetime.strptime(date_str.strip(), f).date()
        except ValueError:
            continue
    
    raise ValueError(f"无法解析日期字符串: {date_str}")


def get_date_range(
    start_date: Union[str, date],
    end_date: Union[str, date],
) -> Tuple[date, date]:
    """解析并返回日期范围元组"""
    if isinstance(start_date, str):
        start_date = parse_date_string(start_date)
    if isinstance(end_date, str):
        end_date = parse_date_string(end_date)
    
    return start_date, end_date


def format_timestamp(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """格式化时间戳为字符串"""
    if dt is None:
        return ""
    return dt.strftime(fmt)


def get_quarter_dates(year: int, quarter: int) -> Tuple[date, date]:
    """
    获取季度的起止日期
    
    :param year: 年份
    :param quarter: 季度 (1-4)
    :return: (季度开始日期, 季度结束日期)
    """
    quarter_starts = {
        1: f"{year}-01-01",
        2: f"{year}-04-01",
        3: f"{year}-07-01",
        4: f"{year}-10-01",
    }
    quarter_ends = {
        1: f"{year}-03-31",
        2: f"{year}-06-30",
        3: f"{year}-09-30",
        4: f"{year}-12-31",
    }
    
    return (
        parse_date_string(quarter_starts[quarter]),
        parse_date_string(quarter_ends[quarter]),
    )
