import requests

tests = [
    "https://www.baidu.com",
    "http://httpbin.org/get",
    "https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.600519&ut=fa5fd1943c7b386f172d6893dbbd1d0c&fields1=f1&fields2=f51&klt=101&fqt=1&beg=20260101&end=20260619&lmt=1"
]

for url in tests:
    print(f"Testing {url} ...")
    try:
        r = requests.get(url, timeout=5)
        print("Success! Status code:", r.status_code)
    except Exception as e:
        print("Failed:", e)
