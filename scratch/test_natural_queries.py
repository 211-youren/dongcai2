import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()

stock_name = "贵州茅台"

queries = {
    "basic": f"{stock_name}最新的价格、涨跌幅、总市值和流通市值是多少？",
    "valuation": f"{stock_name}最新的市盈率PE、市净率PB和净资产收益率ROE是多少？",
    "financial": f"{stock_name}近三期的营业收入、净利润和毛利率是多少？",
    "capital_flow": f"{stock_name}近期的主力资金净流入和北向资金持仓变化情况如何？",
}

for key, q in queries.items():
    print(f"\n--- Querying: {q} ---")
    r = client.query(q)
    print("Success:", r.success)
    tables = r.data.get("tables", []) if r.success and r.data else []
    print("Number of tables returned:", len(tables))
    if tables:
        print("Columns in first table:", tables[0]["columns"])
        print("First row data:", tables[0]["data"][0] if tables[0]["data"] else None)
