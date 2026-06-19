import requests

def fetch_stock_name(stock_code: str) -> str:
    code = stock_code.split('.')[0]
    market = 'sh' if code.startswith(('6', '9')) else 'sz'
    symbol = f"{market}{code}"
    
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,,,1,qfq"
    try:
        r = requests.get(url, timeout=5, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        })
        if r.status_code == 200:
            data = r.json()
            qt_data = data.get("data", {}).get(symbol, {}).get("qt", {}).get(symbol, [])
            if len(qt_data) > 1:
                name = qt_data[1]
                if name:
                    return name
    except Exception as e:
        print(f"Failed to fetch stock name from Tencent: {e}")
    return code

print("Fetching name for 600519:", fetch_stock_name("600519"))
print("Fetching name for 000001:", fetch_stock_name("000001"))
