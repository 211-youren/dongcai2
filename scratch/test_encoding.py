import requests
url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600519,day,,,1,qfq"
r = requests.get(url, timeout=5)
print("r.encoding:", r.encoding)
print("r.apparent_encoding:", r.apparent_encoding)
print("raw content length:", len(r.content))
try:
    print("Decoded with utf-8:")
    print(r.content.decode('utf-8')[:200])
except Exception as e:
    print("utf-8 decode failed:", e)

try:
    print("Decoded with gbk:")
    print(r.content.decode('gbk')[:200])
except Exception as e:
    print("gbk decode failed:", e)
