import socket
import requests

def resolve_dns_udp(domain, dns_server="223.5.5.5"):
    parts = domain.split('.')
    qname = b''
    for p in parts:
        qname += bytes([len(p)]) + p.encode('utf-8')
    qname += b'\x00'
    packet = b'\xaa\xbb\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00' + qname + b'\x00\x01\x00\x01'
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(3)
    try:
        sock.sendto(packet, (dns_server, 53))
        data, _ = sock.recvfrom(512)
        idx = 12 + len(qname) + 4
        # A simple parser for the first A record in DNS answer
        # Skip name (could be compressed 2 bytes or full name)
        if data[idx] & 0xc0 == 0xc0:
            idx += 2
        else:
            while data[idx] != 0:
                idx += data[idx] + 1
            idx += 1
        # Now idx is at Type (2 bytes)
        atype = int.from_bytes(data[idx:idx+2], 'big')
        aclass = int.from_bytes(data[idx+2:idx+4], 'big')
        ttl = int.from_bytes(data[idx+4:idx+8], 'big')
        rdlength = int.from_bytes(data[idx+8:idx+10], 'big')
        if atype == 1 and rdlength == 4: # A record
            ip = ".".join(str(b) for b in data[idx+10:idx+14])
            return ip
    except Exception as e:
        print(f"Failed to resolve {domain} via UDP:", e)
    return None

real_ip = resolve_dns_udp("push2his.eastmoney.com")
print("Real resolved IP for push2his.eastmoney.com:", real_ip)

if real_ip:
    url = f"https://{real_ip}/api/qt/stock/kline/get"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://quote.eastmoney.com/',
        'Accept': '*/*',
        'Host': 'push2his.eastmoney.com',  # CRITICAL: set Host header so the server knows which SSL/domain we want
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
    
    print("\n--- Testing HTTP with Real IP and Host Header ---")
    try:
        # Disable SSL verification since we are accessing via IP and verify=False
        r = requests.get(url.replace("https://", "http://"), headers=headers, params=params, timeout=5)
        print("HTTP Real Status:", r.status_code)
        print("HTTP Real Content length:", len(r.text))
        print("HTTP Real Content:", r.text[:200])
    except Exception as e:
        print("HTTP Real Failed:", e)

    print("\n--- Testing HTTPS with Real IP (verify=False) and Host Header ---")
    try:
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        r = requests.get(url, headers=headers, params=params, verify=False, timeout=5)
        print("HTTPS Real Status:", r.status_code)
        print("HTTPS Real Content length:", len(r.text))
        print("HTTPS Real Content:", r.text[:200])
    except Exception as e:
        print("HTTPS Real Failed:", e)
else:
    print("Could not resolve real IP.")
