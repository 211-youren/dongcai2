import os
import sys
import urllib.request
import socket

print("=== Environment Variables ===")
for k, v in os.environ.items():
    if 'proxy' in k.lower() or 'all' in k.lower():
        print(f"{k}: {v}")

print("\n=== DNS Resolution for push2his.eastmoney.com ===")
try:
    ip = socket.gethostbyname("push2his.eastmoney.com")
    print("Resolved IP:", ip)
except Exception as e:
    print("DNS Resolution failed:", e)

print("\n=== Fetch via urllib (Default opener) ===")
try:
    req = urllib.request.Request(
        "https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.600519&ut=fa5fd1943c7b386f172d6893dbbd1d0c&fields1=f1&fields2=f51&klt=101&fqt=1&beg=20260101&end=20260619&lmt=1",
        headers={'User-Agent': 'Mozilla/5.0'}
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        print("Urllib Status:", r.status)
        print("Urllib Read:", r.read()[:200])
except Exception as e:
    print("Urllib failed:", e)
