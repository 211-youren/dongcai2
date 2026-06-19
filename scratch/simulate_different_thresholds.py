import pandas as pd
import numpy as np
import sys
sys.path.append('.')
from collectors.eastmoney_api import MarketDataCollector
from services.sentiment_storage import SentimentStorage
from strategies.dual_resonance_strategy import DualResonanceStrategy, SimpleSentimentStrategy
from backtester.engine import VectorBacktester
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
df_indicators['rsrs_score'] = (df_indicators['close'] - df_indicators['close'].shift(18)) / df_indicators['close'].shift(18) * 10

min_sentiment_ts = sentiment_df['timestamp'].min()
df_indicators = df_indicators[df_indicators['timestamp'] >= min_sentiment_ts].copy()

print("Testing DualResonanceStrategy:")
# Test standard with modified thresholds
strategy = DualResonanceStrategy(
    rsrs_threshold=0.8,
    sentiment_ma_threshold=0.02,
    sentiment_stop_loss=-0.08,
    momentum_threshold=0.01,
    price_stop_loss=0.04,
    price_take_profit=0.12
)
df_sig = strategy.generate_signals(df_indicators)
bt = VectorBacktester(initial_capital=200000)
res = bt.run(df_sig, price_col='close', signal_col='signal')
print(f"Standard (Adj): Trades: {res.metrics.get('total_trades')}, Win rate: {res.metrics.get('win_rate')}%, Return: {res.metrics.get('total_return_pct')}%")
for t in res.trades:
    print(t)

print("\nTesting SimpleSentimentStrategy:")
strategy_simple = SimpleSentimentStrategy(
    ma_window=5,
    buy_threshold=0.05,
    sell_threshold=-0.05,
    price_stop_loss=0.04,
    price_take_profit=0.12
)
df_sig_simple = strategy_simple.generate_signals(df_indicators)
bt_simple = VectorBacktester(initial_capital=200000)
res_simple = bt_simple.run(df_sig_simple, price_col='close', signal_col='signal')
print(f"Simple (Adj): Trades: {res_simple.metrics.get('total_trades')}, Win rate: {res_simple.metrics.get('win_rate')}%, Return: {res_simple.metrics.get('total_return_pct')}%")
for t in res_simple.trades:
    print(t)
