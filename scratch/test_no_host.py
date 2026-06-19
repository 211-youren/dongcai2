import requests

url = "http://117.184.40.129/api/qt/stock/kline/get"
params = {
    "secid": "1.600519",
    "ut": "fa5fd1943c7b386f172d6893dbbd1d0c",
    "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
    "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
    "klt": "101",
    "fqt": "1",
    "beg": "20260101",
    "end": "20260619",
    "lmt": "5",
}

print("Testing HTTP to raw IP with NO Host header:")
try:
    r = requests.get(url, params=params, timeout=5)
    print("Status:", r.status_code)
    print("Content length:", len(r.text))
    print("Content:", r.text[:200])
except Exception as e:
    print("Failed:", e)
