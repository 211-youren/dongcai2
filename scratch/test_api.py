import requests
import json
url = "http://localhost:8000/api/v1/miaoxiang/stock-overview/600519"
try:
    print("Sending API request with 30s timeout...")
    r = requests.get(url, timeout=30)
    print("Status code:", r.status_code)
    print("Response JSON:")
    print(json.dumps(r.json(), indent=2, ensure_ascii=False))
except Exception as e:
    print("Failed to call API:", e)
