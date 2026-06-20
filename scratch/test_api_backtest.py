import sys
import os
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_backtest_run():
    print("Testing /api/v1/backtest/run endpoint...")
    payload = {
        "stock_code": "600519",  # Kweichow Moutai
        "strategy_name": "DualResonance_RSRS_Sentiment",
        "initial_capital": 100000,
        "use_real_data": True,
        "include_rsrs": True,
        "optimize_parameters": False
    }
    
    response = client.post("/api/v1/backtest/run", json=payload)
    print(f"Status Code: {response.status_code}")
    print("Response Data Preview:")
    try:
        data = response.json()
        if "data" in data and data["data"]:
            res_data = data["data"]
            performance = res_data.get("performance", {})
            trading_stats = res_data.get("trading_stats", {})
            print(f"  Success: {data.get('status')}")
            print(f"  Total Trades: {trading_stats.get('total_trades')}")
            print(f"  Win Rate: {trading_stats.get('win_rate_pct')}%")
            print(f"  Total Return: {performance.get('total_return_pct')}%")
            print(f"  Sharpe Ratio: {performance.get('sharpe_ratio')}")
        else:
            print("  Response:", data)
    except Exception as e:
        print("  Error parsing JSON:", e)
        print("  Raw content:", response.text)

if __name__ == "__main__":
    test_backtest_run()
