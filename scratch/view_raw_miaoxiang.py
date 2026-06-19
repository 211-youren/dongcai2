import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
r = client.query("贵州茅台最新PE和ROE是多少")
print("Success:", r.success)
print("Error:", r.error)
print("Raw Response keys:", list(r.raw_response.keys()) if r.raw_response else None)
print("Raw Response Data keys:", list(r.raw_response.get("data", {}).keys()) if r.raw_response.get("data") else None)
print("\nFull Raw Response:")
print(json.dumps(r.raw_response, indent=2, ensure_ascii=False))
