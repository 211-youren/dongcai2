import requests
import json

def check():
    url = "http://localhost:8000/api/v1/backtest/run"
    payload = {
        "stock_code": "600519",
        "strategy_name": "DualResonance_RSRS_Sentiment",
        "initial_capital": 100000.0,
        "use_real_data": True,
        "include_rsrs": True
    }
    
    try:
        response = requests.post(url, json=payload, timeout=20)
        data = response.json().get('data', {})
        preview = data.get('equity_curve_preview', [])
        print(f"Total preview points returned: {len(preview)}")
        if preview:
            print("First 3 records:")
            print(json.dumps(preview[:3], indent=4))
            print("Last 3 records:")
            print(json.dumps(preview[-3:], indent=4))
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check()
