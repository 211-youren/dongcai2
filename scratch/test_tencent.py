import requests
import json

url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600519,day,,,10,qfq"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

try:
    r = requests.get(url, headers=headers, timeout=5)
    print("Status:", r.status_code)
    data = r.json()
    print("JSON parsed successfully!")
    print(json.dumps(data, indent=2))
except Exception as e:
    print("Failed:", e)
