import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from collectors.miaoxiang_client import MiaoXiangClient
client = MiaoXiangClient()
r = client.query("贵州茅台近三期营业收入、净利润、毛利率、净利率、总资产周转率、权益乘数")
import json
print(json.dumps(r.data, indent=2, ensure_ascii=False))
