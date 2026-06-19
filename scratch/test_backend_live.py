import requests
import json
import sys

BASE_URL = "http://localhost:8000"

def test_stock_overview():
    print("=== [LIVE TEST] 1. Stock Overview & Diagnosis ===")
    url = f"{BASE_URL}/api/v1/miaoxiang/stock-overview/600519?include_technical=true&include_sentiment=true"
    try:
        r = requests.get(url, timeout=30)
        print(f"Status: {r.status_code}")
        if r.status_code == 200:
            data = r.json()
            print("Success!")
            print("Keys in response data:", list(data.get("data", {}).keys()))
            print("ROE:", data["data"]["fundamental"].get("ROE"))
            print("PE:", data["data"]["fundamental"].get("PE"))
            print("PB:", data["data"]["fundamental"].get("PB"))
            print("RSI14:", data["data"]["technical"].get("rsi14"))
            print("AI Diagnosis preview:", str(data["data"].get("ai_diagnosis"))[:150] + "...")
        else:
            print(f"Failed: {r.text}")
    except Exception as e:
        print(f"Error: {e}")

def test_vectorized_backtest():
    print("\n=== [LIVE TEST] 2. Vectorized Backtest ===")
    url = f"{BASE_URL}/api/v1/backtest/run"
    payload = {
        "stock_code": "600519",
        "strategy_name": "DualResonance_RSRS_Sentiment",
        "start_date": "2025-06-02",
        "end_date": "2026-06-02",
        "initial_capital": 200000,
        "use_real_data": True,
        "include_rsrs": True,
        "optimize_parameters": True,
        "strategy_params": {
            "rsrs_threshold": 1.0,
            "sentiment_ma_threshold": 0.0,
            "sentiment_stop_loss": -0.5,
            "momentum_threshold": 0.0,
            "price_stop_loss": 0.04,
            "price_take_profit": 0.12
        }
    }
    try:
        r = requests.post(url, json=payload, timeout=30)
        print(f"Status: {r.status_code}")
        if r.status_code == 200:
            data = r.json()
            print("Success!")
            perf = data["data"]["performance"]
            print(f"Standard Annualized Return: {perf.get('annualized_return_pct')}%")
            print(f"Standard Sharpe: {perf.get('sharpe_ratio')}")
            print(f"Standard Max Drawdown: {perf.get('max_drawdown_pct')}%")
            
            opt = data["data"].get("optimized")
            if opt:
                print("--- AI Optimized Parameters & Metrics ---")
                print("Best Params:", opt.get("params"))
                opt_perf = opt.get("performance", {})
                print(f"Optimized Annualized Return: {opt_perf.get('annualized_return_pct')}%")
                print(f"Optimized Sharpe: {opt_perf.get('sharpe_ratio')}")
                print(f"Optimized Max Drawdown: {opt_perf.get('max_drawdown_pct')}%")
                opt_stats = opt.get("trading_stats", {})
                print(f"Optimized Win Rate: {opt_stats.get('win_rate_pct')}%")
                print(f"Optimized Trades Count: {opt_stats.get('total_trades')}")
            
            print("Sample Trades count:", len(data["data"]["sample_trades"]))
            if data["data"]["sample_trades"]:
                print("First sample trade:", data["data"]["sample_trades"][0])
        else:
            print(f"Failed: {r.text}")
    except Exception as e:
        print(f"Error: {e}")

def test_paper_trading():
    print("\n=== [LIVE TEST] 3. Paper Trading ===")
    try:
        # Get Account
        r = requests.get(f"{BASE_URL}/api/v1/paper_trading/account", timeout=10)
        print(f"Get Account: {r.status_code} | Cash: {r.json()['data']['available_cash']}")
        
        # Get Positions
        r = requests.get(f"{BASE_URL}/api/v1/paper_trading/positions", timeout=10)
        print(f"Get Positions: {r.status_code} | Count: {len(r.json()['data']['positions'])}")
        
        # Place Order
        order_payload = {
            "account_id": "demo_acc_888",
            "stock_code": "茅台",
            "action": "BUY",
            "quantity": 100,
            "price": 1500.0
        }
        r = requests.post(f"{BASE_URL}/api/v1/paper_trading/order", json=order_payload, timeout=10)
        print(f"Place Order: {r.status_code} | Res: {r.json()}")
        
        # Get Positions again
        r = requests.get(f"{BASE_URL}/api/v1/paper_trading/positions", timeout=10)
        print(f"Get Positions After: {r.status_code} | Positions: {r.json()['data']['positions']}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_stock_overview()
    test_vectorized_backtest()
    test_paper_trading()
