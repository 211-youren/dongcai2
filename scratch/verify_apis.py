import sys
from collectors.miaoxiang_client import MiaoXiangClient
from collectors.eastmoney_api import FundamentalCollector

def test_miaoxiang():
    print("Testing MiaoXiangClient with real data...")
    client = MiaoXiangClient()
    try:
        res = client.query("贵州茅台的最新市盈率")
        print("MiaoXiang Response:", res)
    except Exception as e:
        print("MiaoXiang Error:", e)

def test_fundamentals():
    print("Testing FundamentalCollector with real data...")
    collector = FundamentalCollector()
    try:
        res = collector.get_financial_reports("600519")
        print("Fundamental Data length:", len(res))
        if res:
            print("First record:", res[0])
    except Exception as e:
        print("Fundamental Error:", e)

if __name__ == "__main__":
    test_miaoxiang()
    print("-" * 50)
    test_fundamentals()
