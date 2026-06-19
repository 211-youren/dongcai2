# -*- coding: utf-8 -*-
import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
r = client.query("贵州茅台最新PE和ROE是多少")

output = {
    "success": r.success,
    "error": r.error,
    "raw_response": r.raw_response
}

with open("scratch/raw_response.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2, ensure_ascii=False)

print("Saved raw response to scratch/raw_response.json")
