import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import sqlite3
from pathlib import Path

import sys
sys.path.append('.')
from collectors.eastmoney_api import MarketDataCollector
from services.sentiment_storage import SentimentStorage
from strategies.dual_resonance_strategy import DualResonanceStrategy
from backtester.engine import VectorBacktester
from utils.math_utils import calculate_sentiment_indicators

stock_code = "600519"
# Fetch K-line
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

# Fetch sentiment
db_path = Path("data/sentiment_data.db")
storage = SentimentStorage(db_path=str(db_path))
dt_start = datetime(2025, 6, 2)
dt_end = datetime(2026, 6, 2)
sentiment_df = storage.get_sentiment_history(
    stock_code,
    start_date=dt_start,
    end_date=dt_end
)
storage.close()

print(f"Loaded {len(kline_df)} K-lines, {len(sentiment_df)} sentiments.")
min_sentiment_ts = sentiment_df['timestamp'].min()
print(f"Earliest sentiment date: {min_sentiment_ts}")

# 1. No Filtering (Original behavior)
df_indicators_orig = calculate_sentiment_indicators(
    kline_df,
    sentiment_df,
    ma_windows=[3, 5, 10, 20],
    momentum_periods=[1, 3, 5]
)
df_indicators_orig['rsrs_score'] = (df_indicators_orig['close'] - df_indicators_orig['close'].shift(18)) / df_indicators_orig['close'].shift(18) * 10

strategy_orig = DualResonanceStrategy(
    rsrs_threshold=1.0,
    sentiment_ma_threshold=0.0,
    sentiment_stop_loss=-0.5,
    momentum_threshold=0.0,
    price_stop_loss=0.04,
    price_take_profit=0.12
)
df_signals_orig = strategy_orig.generate_signals(df_indicators_orig)
bt_orig = VectorBacktester(initial_capital=200000)
res_orig = bt_orig.run(df_signals_orig, price_col='close', signal_col='signal')
print("\n--- ORIGINAL BACKTEST ---")
print(f"Trades: {res_orig.metrics.get('total_trades')}, Win rate: {res_orig.metrics.get('win_rate')}%, Return: {res_orig.metrics.get('total_return_pct')}%")
print("Trades log:")
for t in res_orig.trades:
    print(t)

# 2. Filtering by Min Sentiment Date
df_indicators_filt = df_indicators_orig[df_indicators_orig['timestamp'] >= min_sentiment_ts].copy()
strategy_filt = DualResonanceStrategy(
    rsrs_threshold=1.0,
    sentiment_ma_threshold=0.0,
    sentiment_stop_loss=-0.5,
    momentum_threshold=0.0,
    price_stop_loss=0.04,
    price_take_profit=0.12
)
df_signals_filt = strategy_filt.generate_signals(df_indicators_filt)
bt_filt = VectorBacktester(initial_capital=200000)
res_filt = bt_filt.run(df_signals_filt, price_col='close', signal_col='signal')
print("\n--- FILTERED BY MIN SENTIMENT DATE ---")
print(f"Trades: {res_filt.metrics.get('total_trades')}, Win rate: {res_filt.metrics.get('win_rate')}%, Return: {res_filt.metrics.get('total_return_pct')}%")
print("Trades log:")
for t in res_filt.trades:
    print(t)
