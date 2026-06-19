# 工具函数模块（延迟导入，避免循环依赖）

def _import_logger():
    try:
        from .logger import get_logger, setup_logging
        return get_logger, setup_logging
    except ImportError:
        import logging
        return lambda name=None: logging.getLogger(name or __name__), lambda: None

def _import_date_utils():
    try:
        from .date_utils import (
            get_latest_trade_date,
            is_trading_time,
            parse_date_string,
            get_date_range,
            format_timestamp,
            get_quarter_dates,
        )
        return {
            'get_latest_trade_date': get_latest_trade_date,
            'is_trading_time': is_trading_time,
            'parse_date_string': parse_date_string,
            'get_date_range': get_date_range,
            'format_timestamp': format_timestamp,
            'get_quarter_dates': get_quarter_dates,
        }
    except ImportError:
        return {}

def _import_math_utils():
    try:
        from .math_utils import (
            calculate_sentiment_indicators,
            generate_trading_signal,
            get_latest_indicators,
            SentimentFeaturesAccessor,
        )
        return {
            'calculate_sentiment_indicators': calculate_sentiment_indicators,
            'generate_trading_signal': generate_trading_signal,
            'get_latest_indicators': get_latest_indicators,
            'SentimentFeaturesAccessor': SentimentFeaturesAccessor,
        }
    except ImportError:
        return {}

__all__ = [
    'get_logger', 'setup_logging',
    'get_latest_trade_date', 'is_trading_time',
    'parse_date_string', 'get_date_range', 'format_timestamp',
    'calculate_sentiment_indicators',
    'generate_trading_signal',
    'get_latest_indicators',
    'SentimentFeaturesAccessor',
]
