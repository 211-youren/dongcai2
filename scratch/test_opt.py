import sys
import os
import asyncio
from datetime import datetime, date

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np

async def test_opt():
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
    
    from strategies.dual_resonance_strategy import DualResonanceStrategy
    from backtester.engine import VectorBacktester
    
    rsrs_opts = [0.5, 0.8, 1.2]
    sent_ma_opts = [-0.02, 0.0, 0.02]
    stop_loss_opts = [-0.15, -0.08]
    mom_opts = [-0.02, 0.0, 0.02]
    price_sl_opts = [0.0, 0.03, 0.05]
    price_tp_opts = [0.0, 0.10, 0.15]
    
    best_score = -99999999
    best_params = None
    best_metrics = None
    
    results = []
    
    for r_t in rsrs_opts:
        for s_ma in sent_ma_opts:
            for s_sl in stop_loss_opts:
                for m_t in mom_opts:
                    for p_sl in price_sl_opts:
                        for p_tp in price_tp_opts:
                            opt_strat = DualResonanceStrategy(
                                rsrs_threshold=r_t,
                                sentiment_ma_threshold=s_ma,
                                sentiment_stop_loss=s_sl,
                                momentum_threshold=m_t,
                                price_stop_loss=p_sl,
                                price_take_profit=p_tp
                            )
                            df_sig = opt_strat.generate_signals(df_indicators)
                            opt_bt = VectorBacktester(
                                initial_capital=100000.0,
                                transaction_cost=0.001,
                                slippage=0.0005,
                                risk_free_rate=0.03
                            )
                            opt_res = opt_bt.run(df_sig, strategy_name="opt", price_col='close', signal_col='signal')
                            
                            win_rate = opt_res.metrics.get('win_rate', 0.0)
                            total_trades = opt_res.metrics.get('total_trades', 0)
                            sharpe = opt_res.metrics.get('sharpe_ratio', 0.0)
                            ann_ret = opt_res.metrics.get('annualized_return_pct', 0.0)
                            
                            score = win_rate * 10000 + sharpe * 100 + ann_ret
                            if total_trades < 2:
                                score -= 50000
                                
                            results.append({
                                'params': (r_t, s_ma, s_sl, m_t, p_sl, p_tp),
                                'trades': total_trades,
                                'win_rate': win_rate,
                                'sharpe': sharpe,
                                'ann_ret': ann_ret,
                                'score': score
                            })
                            
                            if score > best_score:
                                best_score = score
                                best_params = (r_t, s_ma, s_sl, m_t, p_sl, p_tp)
                                best_metrics = opt_res.metrics
                                
    df_res = pd.DataFrame(results)
    print("\nTop 10 configurations by score:")
    print(df_res.sort_values('score', ascending=False).head(10).to_string())
    
    print("\nBest params:", best_params)
    print("Best metrics:", best_metrics)

if __name__ == "__main__":
    asyncio.run(test_opt())
