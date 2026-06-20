import sys
import os
import asyncio
from datetime import datetime, date

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

async def test_run():
    # Setup test request
    # We can fetch the data and run strategies
    from collectors.eastmoney_api import MarketDataCollector
    
    collector = MarketDataCollector()
    code_with_market = "600519.SH"
    raw_klines = collector.get_daily_kline(
        stock_code=code_with_market,
        start_date="20260210",
        end_date="20260619",
        adjust_type="qfq"
    )
    
    kline_df = pd.DataFrame(raw_klines)
    kline_df['date'] = pd.to_datetime(kline_df['timestamp'])
    kline_df.rename(columns={
        'open_price': 'open', 'high_price': 'high',
        'low_price': 'low', 'close_price': 'close'
    }, inplace=True)
    
    from services.sentiment_storage import SentimentStorage
    storage = SentimentStorage(db_path="data/sentiment_data.db")
    real_sentiment = storage.get_sentiment_history(
        "600519",
        start_date=datetime(2026, 2, 10),
        end_date=datetime(2026, 6, 20)
    )
    storage.close()
    
    from utils.math_utils import calculate_sentiment_indicators
    df_indicators = calculate_sentiment_indicators(
        kline_df,
        real_sentiment,
        ma_windows=[3, 5, 10, 20],
        momentum_periods=[1, 3, 5]
    )
    
    print("df_indicators cols:", df_indicators.columns)
    print("df_indicators length:", len(df_indicators))
    
    # Run optimization
    from strategies.dual_resonance_strategy import DualResonanceStrategy
    from backtester.engine import VectorBacktester
    
    # Run with default strategy
    strategy = DualResonanceStrategy(
        rsrs_threshold=1.0,
        sentiment_ma_threshold=0.0,
        sentiment_stop_loss=-0.5,
        momentum_threshold=0.0,
        price_stop_loss=0.0,
        price_take_profit=0.0
    )
    df_signals = strategy.generate_signals(df_indicators)
    print("\nDefault Strategy Signals:")
    print("Signal value counts:")
    print(df_signals['signal'].value_counts())
    
    bt = VectorBacktester(initial_capital=100000.0)
    res = bt.run(df_signals, strategy_name="test_default")
    print("\nDefault Backtest Metrics:")
    for k, v in res.metrics.items():
        print(f"  {k}: {v}")
    
    print("\nTrades:")
    for t in res.trades:
        print(t)

if __name__ == "__main__":
    asyncio.run(test_run())
