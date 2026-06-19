"""
Sentiment Feature Engineering Utilities
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

try:
    from schemas.sentiment_timeseries import (
        SentimentTrend,
        AnomalyType,
    )
    HAS_SCHEMAS = True
except ImportError:
    HAS_SCHEMAS = False
    class SentimentTrend:
        RISING = "rising"
        FALLING = "falling"
        STABLE = "stable"
        VOLATILE = "volatile"
    
    class AnomalyType:
        SPIKE = "spike"
        DROP = "drop"
        REVERSAL = "reversal"
        DIVERGENCE = "divergence"


def calculate_sentiment_indicators(
    df_kline: pd.DataFrame,
    df_sentiment: pd.DataFrame,
    ma_windows: list = [3, 5, 10, 20],
    momentum_periods: list = [1, 3, 5]
) -> pd.DataFrame:
    
    if df_kline.empty or df_sentiment.empty:
        logger.warning("Empty input data")
        return pd.DataFrame()
    
    required_kline_cols = {'timestamp'}
    required_sentiment_cols = {'timestamp', 'avg_sentiment_score'}
    
    if not required_kline_cols.issubset(df_kline.columns):
        raise ValueError(f"df_kline missing columns: {required_kline_cols - set(df_kline.columns)}")
    
    if not required_sentiment_cols.issubset(df_sentiment.columns):
        raise ValueError(f"df_sentiment missing columns: {required_sentiment_cols - set(df_sentiment.columns)}")
    
    try:
        df_kline = df_kline.copy()
        df_sentiment = df_sentiment.copy()
        df_kline['timestamp'] = pd.to_datetime(df_kline['timestamp']).dt.tz_localize(None)
        df_sentiment['timestamp'] = pd.to_datetime(df_sentiment['timestamp']).dt.tz_localize(None)
        df_kline = df_kline.dropna(subset=['timestamp'])
        df_sentiment = df_sentiment.dropna(subset=['timestamp'])

        df = pd.merge_asof(
            df_kline.sort_values('timestamp'),
            df_sentiment.sort_values('timestamp'),
            on='timestamp',
            direction='backward'
        )
        
        logger.debug(f"Merged data shape: {df.shape}")
        logger.debug(f"Merged columns: {list(df.columns)}")
        
        # Validate that critical column exists after merge
        if 'avg_sentiment_score' not in df.columns:
            raise ValueError(
                f"'avg_sentiment_score' column missing after merge. "
                f"Available columns: {list(df.columns)}. "
                f"Ensure df_sentiment contains 'avg_sentiment_score' column."
            )
        
    except Exception as e:
        logger.error(f"Merge failed: {e}")
        raise
    
    for window in ma_windows:
        col_name = f'sentiment_ma{window}'
        df[col_name] = df['avg_sentiment_score'].rolling(
            window=window, 
            min_periods=1
        ).mean()
    
    for period in momentum_periods:
        col_name = f'sentiment_momentum_{period}d'
        df[col_name] = df['avg_sentiment_score'].diff(periods=period)
    
    if 1 in momentum_periods:
        df['sentiment_momentum'] = df['sentiment_momentum_1d']
    else:
        df['sentiment_momentum'] = df['avg_sentiment_score'].diff()
    
    df = _detect_trend(df, ma_windows)
    df = _detect_anomalies(df)
    
    return df


def _detect_trend(
    df: pd.DataFrame, 
    ma_windows: list = [3, 5, 10, 20],
    short_window: int = 3,
    long_window: int = 10
) -> pd.DataFrame:
    
    short_col = f'sentiment_ma{short_window}' if f'sentiment_ma{short_window}' in df.columns else 'avg_sentiment_score'
    long_col = f'sentiment_ma{long_window}' if f'sentiment_ma{long_window}' in df.columns else None
    
    def classify_trend(row):
        if pd.isna(row[short_col]) or (long_col and pd.isna(row[long_col])):
            return "stable"
        
        short_val = row[short_col]
        long_val = row[long_col] if long_col else short_val
        
        diff = short_val - long_val
        
        if diff > 0.15:
            return "rising"
        elif diff < -0.15:
            return "falling"
        elif abs(diff) < 0.05:
            return "stable"
        else:
            return "volatile"
    
    def calc_strength(row):
        if pd.isna(row[short_col]) or (long_col and pd.isna(row[long_col])):
            return 0.0
        
        short_val = row[short_col]
        long_val = row[long_col] if long_col else short_val
        
        strength = min(abs(short_val - long_val), 1.0)
        return round(strength, 4)
    
    df['trend'] = df.apply(classify_trend, axis=1)
    df['trend_strength'] = df.apply(calc_strength, axis=1)
    
    return df


def _detect_anomalies(
    df: pd.DataFrame,
    threshold_std: float = 2.0,
    lookback: int = 20
) -> pd.DataFrame:
    
    if len(df) < lookback:
        df['is_anomaly'] = False
        df['anomaly_type'] = None
        df['anomaly_score'] = 0.0
        return df
    
    score_col = 'avg_sentiment_score'
    momentum_col = 'sentiment_momentum' if 'sentiment_momentum' in df.columns else None
    
    rolling_mean = df[score_col].rolling(window=lookback, min_periods=1).mean()
    rolling_std = df[score_col].rolling(window=lookback, min_periods=1).std().fillna(0)
    
    z_scores = ((df[score_col] - rolling_mean) / rolling_std.replace(0, 1)).fillna(0)
    
    if momentum_col:
        momentum_abs = df[momentum_col].abs()
        momentum_threshold = momentum_abs.rolling(window=lookback).quantile(0.95).fillna(0)
    else:
        momentum_abs = pd.Series(0, index=df.index)
        momentum_threshold = 0
    
    anomaly_score = (z_scores.abs() / threshold_std + 
                    (momentum_abs / momentum_threshold.replace(0, 1)) * 0.5)
    anomaly_score = anomaly_score.clip(0, 1)
    
    def classify_anomaly(row):
        if row['is_anomaly']:
            score = row[score_col] if not pd.isna(row[score_col]) else 0
            mom = row[momentum_col] if momentum_col and not pd.isna(row.get(momentum_col)) else 0
            
            if mom > 0.3:
                return "spike"
            elif mom < -0.3:
                return "drop"
            elif abs(score) > 0.5:
                return "reversal"
            else:
                return "divergence"
        return None
    
    df['is_anomaly'] = z_scores.abs() > threshold_std
    df['anomaly_type'] = df.apply(classify_anomaly, axis=1)
    df['anomaly_score'] = anomaly_score.round(4)
    
    return df


def generate_trading_signal(
    df: pd.DataFrame,
    ma_short: int = 5,
    ma_long: int = 20,
    buy_threshold: float = 0.3,
    sell_threshold: float = -0.3
) -> pd.DataFrame:
    
    short_col = f'sentiment_ma{ma_short}'
    long_col = f'sentiment_ma{ma_long}'
    score_col = 'avg_sentiment_score'
    
    required_cols = {score_col}
    if short_col in df.columns:
        required_cols.add(short_col)
    if long_col in df.columns:
        required_cols.add(long_col)
    
    if not required_cols.issubset(df.columns):
        logger.warning(f"Missing columns for signal generation: {required_cols - set(df.columns)}")
        df['signal'] = 'hold'
        df['signal_strength'] = 0.0
        return df
    
    def generate_signal(row):
        score = row[score_col] if not pd.isna(row[score_col]) else 0
        short_ma = row[short_col] if short_col in df.columns and not pd.isna(row.get(short_col)) else score
        long_ma = row[long_col] if long_col in df.columns and not pd.isna(row.get(long_col)) else score
        
        strength = min(abs(score), 1.0)
        
        if score > buy_threshold and short_ma > long_ma:
            if score > 0.6:
                return ('strong_buy', strength)
            return ('buy', strength)
        elif score < sell_threshold or short_ma < long_ma:
            if score < -0.6:
                return ('strong_sell', strength)
            return ('sell', strength)
        else:
            return ('hold', strength * 0.3)
    
    signals = df.apply(generate_signal, axis=1)
    df['signal'] = signals.apply(lambda x: x[0])
    df['signal_strength'] = signals.apply(lambda x: x[1]).round(4)
    
    return df


def get_latest_indicators(
    df: pd.DataFrame
) -> Optional[Dict[str, Any]]:
    
    if df.empty:
        return None
    
    latest = df.iloc[-1]
    
    indicators = {
        'timestamp': latest.get('timestamp'),
        'raw_score': latest.get('avg_sentiment_score'),
        'ma_3': latest.get('sentiment_ma3'),
        'ma_5': latest.get('sentiment_ma5'),
        'ma_10': latest.get('sentiment_ma10'),
        'ma_20': latest.get('sentiment_ma20'),
        'momentum_1d': latest.get('sentiment_momentum_1d') or latest.get('sentiment_momentum'),
        'trend': latest.get('trend'),
        'trend_strength': latest.get('trend_strength'),
        'is_anomaly': latest.get('is_anomaly', False),
        'anomaly_type': latest.get('anomaly_type'),
        'signal': latest.get('signal'),
        'signal_strength': latest.get('signal_strength'),
    }
    
    return indicators


@pd.api.extensions.register_series_accessor("sentiment_features")
class SentimentFeaturesAccessor:
    
    def __init__(self, obj):
        self._obj = obj
    
    def ma(self, window: int = 5) -> pd.Series:
        return self._obj.rolling(window=window, min_periods=1).mean()
    
    def momentum(self, period: int = 1) -> pd.Series:
        return self._obj.diff(periods=period)
    
    def volatility(self, window: int = 20) -> pd.Series:
        return self._obj.rolling(window=window, min_periods=1).std()
    
    def z_score(self, window: int = 20) -> pd.Series:
        rolling_mean = self._obj.rolling(window=window, min_periods=1).mean()
        rolling_std = self._obj.rolling(window=window, min_periods=1).std().fillna(0)
        return ((self._obj - rolling_mean) / rolling_std.replace(0, 1)).fillna(0)


__all__ = [
    'calculate_sentiment_indicators',
    'generate_trading_signal',
    'get_latest_indicators',
    'SentimentFeaturesAccessor',
]


if __name__ == "__main__":
    print("=" * 70)
    print("  Sentiment Feature Engineering Test")
    print("=" * 70)
    
    dates = pd.date_range('2026-06-01', periods=30, freq='D')
    
    kline_data = pd.DataFrame({
        'timestamp': dates,
        'close': np.random.normal(loc=1500, scale=50, size=len(dates)).cumsum(),
        'volume': np.random.randint(1000000, 5000000, size=len(dates))
    })
    
    sentiment_data = pd.DataFrame({
        'timestamp': dates,
        'avg_sentiment_score': np.random.uniform(-0.8, 0.6, size=len(dates)),
        'bullish_ratio': np.random.uniform(0.2, 0.5, size=len(dates)),
        'bearish_ratio': np.random.uniform(0.2, 0.5, size=len(dates)),
        'total_posts': np.random.randint(30, 80, size=len(dates))
    })
    
    result = calculate_sentiment_indicators(kline_data, sentiment_data)
    
    print(f"\nInput Data:")
    print(f"  K-line records: {len(kline_data)}")
    print(f"  Sentiment records: {len(sentiment_data)}")
    
    print(f"\nOutput Columns:")
    for col in result.columns:
        print(f"  - {col}")
    
    print(f"\nLatest Indicators:")
    latest = get_latest_indicators(result)
    if latest:
        for key, value in latest.items():
            if value is not None:
                if isinstance(value, (int, float)):
                    print(f"  {key}: {value:+.4f}" if isinstance(value, float) else f"  {key}: {value}")
                else:
                    print(f"  {key}: {value}")
    
    print("\n" + "=" * 70)
