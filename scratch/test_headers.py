import requests

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://quote.eastmoney.com/',
    'Accept': '*/*',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
}

url_his = "https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.600519&ut=fa5fd1943c7b386f172d6893dbbd1d0c&fields1=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61&klt=101&fqt=1&beg=20260101&end=20260619&lmt=10"
url_list = "https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=10&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:0+t:6&fields=f12,f14"

print("--- Testing HTTPS with Browser Headers ---")
try:
    r = requests.get(url_his, headers=headers, timeout=5)
    print("His Status:", r.status_code)
    print("His Content:", r.text[:200])
except Exception as e:
    print("His Failed:", e)

try:
    r = requests.get(url_list, headers=headers, timeout=5)
    print("List Status:", r.status_code)
    print("List Content:", r.text[:200])
except Exception as e:
    print("List Failed:", e)

print("\n--- Testing HTTP (instead of HTTPS) with Browser Headers ---")
try:
    r = requests.get(url_his.replace("https://", "http://"), headers=headers, timeout=5)
    print("HTTP His Status:", r.status_code)
    print("HTTP His Content:", r.text[:200])
except Exception as e:
    print("HTTP His Failed:", e)

try:
    r = requests.get(url_list.replace("https://", "http://"), headers=headers, timeout=5)
    print("HTTP List Status:", r.status_code)
    print("HTTP List Content:", r.text[:200])
except Exception as e:
    print("HTTP List Failed:", e)
