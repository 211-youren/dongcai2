import pandas as pd
import numpy as np
import sys
sys.path.append('.')
from collectors.eastmoney_api import MarketDataCollector
from services.sentiment_storage import SentimentStorage
from utils.math_utils import calculate_sentiment_indicators
from pathlib import Path
from datetime import datetime

stock_code = "600519"
collector = MarketDataCollector()
code_with_market = f"{stock_code}.SH"
raw_klines = collector.get_daily_kline(
    stock_code=code_with_market,
    start_date="20250602",
    end_date="20260602",
    adjust_type="qfq"
)

kline_df = pd.DataFrame(raw_klines)
kline_df['date'] = pd.to_datetime(kline_df['timestamp'])
kline_df.rename(columns={
    'open_price': 'open', 'high_price': 'high',
    'low_price': 'low', 'close_price': 'close'
}, inplace=True)

db_path = Path("data/sentiment_data.db")
storage = SentimentStorage(db_path=str(db_path))
sentiment_df = storage.get_sentiment_history(
    stock_code,
    start_date=datetime(2025, 6, 2),
    end_date=datetime(2026, 6, 2)
)
storage.close()

df_indicators = calculate_sentiment_indicators(
    kline_df,
    sentiment_df,
    ma_windows=[3, 5, 10, 20],
    momentum_periods=[1, 3, 5]
)

print("sentiment_ma5 stats:")
print(df_indicators['sentiment_ma5'].describe())

print("\nRows where sentiment_ma5 < -0.10:")
print(df_indicators[df_indicators['sentiment_ma5'] < -0.10][['timestamp', 'sentiment_ma5', 'avg_sentiment_score']])
