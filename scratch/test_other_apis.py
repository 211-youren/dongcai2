import requests

tests = [
    # 1. Sina K-line API
    ("Sina K-line", "http://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=sh600519&scale=240&ma=no&datalen=10"),
    # 2. Sina Realtime API
    ("Sina Realtime", "http://hq.sinajs.cn/list=sh600519"),
    # 3. NetEase (163) CSV history API
    ("NetEase CSV", "http://quotes.money.163.com/service/chddata.html?code=0600519&start=20260101&end=20260619&fields=TCLOSE;HIGH;LOW;TOPEN;LCLOSE;CHG;PCHG;TURNOVER;VOTURNOVER;VATURNOVER;TCAP;MCAP"),
    # 4. Tencent K-line API
    ("Tencent K-line", "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?_var=kline_day&param=sh600519,day,,,10,qfq"),
]

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

for name, url in tests:
    print(f"Testing {name} ({url}) ...")
    try:
        r = requests.get(url, headers=headers, timeout=5)
        print(f"  {name} Success! Status code: {r.status_code}")
        print(f"  Content snippet: {r.text[:200]}")
    except Exception as e:
        print(f"  {name} Failed: {e}")
