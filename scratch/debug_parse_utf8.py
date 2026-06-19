# -*- coding: utf-8 -*-
import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
# Using Chinese name with proper coding header
r = client.query("贵州茅台最新PE和ROE是多少")

print("r.success:", r.success)
print("r.error:", r.error)
raw = r.raw_response

tables = (raw.get("data") or {}).get("dataTableDTOList", [])
print(f"Found {len(tables)} tables in dataTableDTOList")
if tables:
    print("Columns:", tables[0]["nameMap"])
