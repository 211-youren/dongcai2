import requests
import urllib.parse

def resolve_stock(query: str):
    url = f"https://smartbox.gtimg.cn/s3/?q={urllib.parse.quote(query)}&t=all"
    r = requests.get(url, timeout=5)
    print("Response text:")
    print(r.text)
    # Parse lines
    lines = r.text.strip().split("\n")
    for line in lines:
        if "~" in line:
            parts = line.split("~")
            print("Parsed parts:", parts)

print("=== Search '茅台' ===")
resolve_stock("茅台")

print("\n=== Search '600519' ===")
resolve_stock("600519")

print("\n=== Search '平安银行' ===")
resolve_stock("平安银行")
