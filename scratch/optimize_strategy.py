import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd
import numpy as np
from datetime import datetime
from collectors.eastmoney_api import MarketDataCollector
from services.sentiment_storage import SentimentStorage
from utils.math_utils import calculate_sentiment_indicators
from strategies.dual_resonance_strategy import DualResonanceStrategy
from backtester.engine import VectorBacktester

def main():
    collector = MarketDataCollector()
    klines = collector.get_daily_kline('600519.SH', '20250602', '20260602')
    if not klines:
        print("Failed to fetch K-lines")
        return
        
    kline_df = pd.DataFrame(klines)
    kline_df['date'] = pd.to_datetime(kline_df['timestamp'])
    kline_df.rename(columns={
        'open_price': 'open', 
        'high_price': 'high', 
        'low_price': 'low', 
        'close_price': 'close'
    }, inplace=True)
    
    storage = SentimentStorage('data/sentiment_data.db')
    s_df = storage.get_sentiment_history('600519', datetime(2025, 6, 2), datetime(2026, 6, 2))
    storage.close()
    
    df_ind = calculate_sentiment_indicators(kline_df, s_df)
    df_ind['rsrs_score'] = (df_ind['close'] - df_ind['close'].shift(18)) / df_ind['close'].shift(18) * 10
    
    bt = VectorBacktester(initial_capital=200000)
    
    print(f"{'RSRS_Thr':<10} | {'SL':<8} | {'Trades':<6} | {'Return':<8} | {'Sharpe':<8} | {'Win Rate':<8}")
    print("-" * 65)
    
    for thr in [1.5, 1.0, 0.5, 0.2, 0.0, -0.2]:
        for sl in [-0.5, -0.4, -0.3, -0.2, -0.1, -0.05, 0.0]:
            st = DualResonanceStrategy(rsrs_threshold=thr, sentiment_stop_loss=sl)
            df_sig = st.generate_signals(df_ind)
            res = bt.run(df_sig)
            
            m = res.metrics
            print(f"{thr:<10.1f} | {sl:<8.2f} | {m.get('total_trades'):<6} | {m.get('total_return_pct'):<7.2f}% | {m.get('sharpe_ratio'):<8.3f} | {m.get('win_rate'):<8.2f}%")

if __name__ == "__main__":
    main()
