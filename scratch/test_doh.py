import requests
import json
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def resolve_doh_ali(domain):
    # Query Alibaba DNS over HTTPS (DoH) JSON API
    url = f"https://dns.alidns.com/resolve?name={domain}&type=1"
    try:
        r = requests.get(url, timeout=5)
        data = r.json()
        print("DoH Response:", json.dumps(data, indent=2))
        answers = data.get("Answer", [])
        for ans in answers:
            if ans.get("type") == 1: # A record
                return ans.get("data")
    except Exception as e:
        print("DoH failed:", e)
    return None

real_ip = resolve_doh_ali("push2his.eastmoney.com")
print("Real IP via DoH:", real_ip)

if real_ip:
    url = f"https://{real_ip}/api/qt/stock/kline/get"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://quote.eastmoney.com/',
        'Accept': '*/*',
        'Host': 'push2his.eastmoney.com',
    }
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
    
    print("\n--- Testing HTTP with Real IP ---")
    try:
        r = requests.get(url.replace("https://", "http://"), headers=headers, params=params, timeout=5)
        print("HTTP Status:", r.status_code)
        print("HTTP Response:", r.text[:200])
    except Exception as e:
        print("HTTP Failed:", e)

    print("\n--- Testing HTTPS with Real IP (verify=False) ---")
    try:
        r = requests.get(url, headers=headers, params=params, verify=False, timeout=5)
        print("HTTPS Status:", r.status_code)
        print("HTTPS Response:", r.text[:200])
    except Exception as e:
        print("HTTPS Failed:", e)
