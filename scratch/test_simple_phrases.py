import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()

stock_name = "贵州茅台"

queries = {
    "basic": f"{stock_name}最新价格和市值",
    "valuation": f"{stock_name}最新PE、PB和ROE",
    "financial": f"{stock_name}最新营业收入和净利润",
    "capital_flow": f"{stock_name}最新主力资金净流入",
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
