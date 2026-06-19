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

# Search grid for DualResonance
rsrs_opts = [0.3, 0.5, 0.8, 1.0, 1.2, 1.5]
sent_ma_opts = [-0.10, -0.05, -0.02, 0.0, 0.02, 0.05, 0.10]
stop_loss_opts = [-0.20, -0.15, -0.10, -0.05, -0.02]
mom_opts = [-0.05, -0.02, 0.0, 0.02, 0.05]
price_sl_opts = [0.0, 0.02, 0.03, 0.05, 0.08]
price_tp_opts = [0.0, 0.05, 0.10, 0.15, 0.20]

best_win_rate = -1.0
best_params = {}
best_trades = 0
best_ret = 0.0

print("Searching DualResonance Strategy...")
count = 0
for r_t in rsrs_opts:
    for s_ma in sent_ma_opts:
        for s_sl in stop_loss_opts:
            for m_t in mom_opts:
                for p_sl in price_sl_opts:
                    for p_tp in price_tp_opts:
                        count += 1
                        # Sample 1000 combinations to avoid taking too long
                        if count % 15 != 0:
                            continue
                        opt_strat = DualResonanceStrategy(
                            rsrs_threshold=r_t,
                            sentiment_ma_threshold=s_ma,
                            sentiment_stop_loss=s_sl,
                            momentum_threshold=m_t,
                            price_stop_loss=p_sl,
                            price_take_profit=p_tp
                        )
                        df_sig = opt_strat.generate_signals(df_indicators)
                        opt_bt = VectorBacktester(initial_capital=200000)
                        opt_res = opt_bt.run(df_sig, strategy_name="opt", price_col='close', signal_col='signal')
                        
                        win_rate = opt_res.metrics.get('win_rate', 0.0)
                        total_trades = opt_res.metrics.get('total_trades', 0)
                        ann_ret = opt_res.metrics.get('annualized_return_pct', 0.0)
                        
                        if total_trades >= 1:
                            if win_rate > best_win_rate or (win_rate == best_win_rate and ann_ret > best_ret):
                                best_win_rate = win_rate
                                best_params = {
                                    "rsrs_threshold": r_t,
                                    "sentiment_ma_threshold": s_ma,
                                    "sentiment_stop_loss": s_sl,
                                    "momentum_threshold": m_t,
                                    "price_stop_loss": p_sl,
                                    "price_take_profit": p_tp
                                }
                                best_trades = total_trades
                                best_ret = ann_ret

print(f"Best DualResonance Win Rate: {best_win_rate}%, trades: {best_trades}, return: {best_ret}%")
print("Best params:", best_params)
