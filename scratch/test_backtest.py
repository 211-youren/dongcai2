import requests
import json

def test_backtest():
    url = "http://localhost:8000/api/v1/backtest/run"
    payload = {
        "stock_code": "600519",
        "strategy_name": "DualResonance_RSRS_Sentiment",
        "initial_capital": 100000.0,
        "use_real_data": True,
        "include_rsrs": True,
        "optimize_parameters": True
    }
    
    print("Sending backtest request with both RSRS and Real Sentiment checked...")
    try:
        response = requests.post(url, json=payload, timeout=20)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        if response.status_code == 200:
            print("Success! Backtest result summary:")
            performance = result['data']['performance']
            stats = result['data']['trading_stats']
            print("Default parameters performance:")
            print(json.dumps(performance, indent=4, ensure_ascii=False))
            print(json.dumps(stats, indent=4, ensure_ascii=False))
            print(f"Total trades (default): {stats['total_trades']}")
            
            if 'optimized' in result['data'] and result['data']['optimized']:
                print("\nOptimized parameters result:")
                opt_data = result['data']['optimized']
                print(f"Optimal parameters: {opt_data['params']}")
                print(f"Optimized performance: {json.dumps(opt_data['performance'], indent=4, ensure_ascii=False)}")
                print(f"Optimized trading stats: {json.dumps(opt_data['trading_stats'], indent=4, ensure_ascii=False)}")
            
            # Check if trades is non-zero
            if stats['total_trades'] > 0 or ('optimized' in result['data'] and result['data']['optimized'] and result['data']['optimized']['trading_stats']['total_trades'] > 0):
                print("\nSUCCESS: Trades are actively generated and metrics are calculated!")
            else:
                print("\nWARNING: Total trades is still 0!")
        else:
            print("Error details:")
            print(result)
    except Exception as e:
        print(f"Connection failed: {e}")

if __name__ == "__main__":
    test_backtest()
