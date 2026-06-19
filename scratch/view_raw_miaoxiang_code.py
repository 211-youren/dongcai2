import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
r = client.query("600519市盈率PE、市净率PB、净资产收益率ROE")
print("Success:", r.success)
print("Error:", r.error)
print("dataTableDTOList len:", len(r.raw_response.get("data", {}).get("dataTableDTOList", [])) if r.raw_response.get("data") else 0)
print("\nFull Raw Response:")
print(json.dumps(r.raw_response, indent=2, ensure_ascii=False))
