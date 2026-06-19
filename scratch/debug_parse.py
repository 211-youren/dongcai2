import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
r = client.query("600519市盈率PE、市净率PB、净资产收益率ROE")

print("r.success:", r.success)
print("r.error:", r.error)
raw = r.raw_response

print("Running _parse_query_result manually with print statements:")
tables = (raw.get("data") or {}).get("dataTableDTOList", [])
print(f"Found {len(tables)} tables in dataTableDTOList")

for idx, table in enumerate(tables):
    name_map = table.get("nameMap", {})
    table_content = table.get("rawTable") or table.get("table") or {}
    print(f"\nTable {idx}:")
    print("  nameMap:", name_map)
    print("  table_content keys:", list(table_content.keys()))
    
    head_name = table_content.get("headName", [])
    print("  headName:", head_name)
    if not head_name:
        print("  WARNING: headName is empty!")
        continue
        
    columns = ["date"] + [name_map[k] for k in table_content.keys() if k in name_map]
    print("  columns:", columns)
    records = []
    
    for i in range(len(head_name)):
        record = {"date": head_name[i]}
        for k, val_list in table_content.items():
            if k in name_map:
                print(f"    Key {k} is in nameMap. val_list length: {len(val_list)}. i: {i}")
                if i < len(val_list):
                    record[name_map[k]] = val_list[i]
        records.append(record)
    
    print(f"  Generated {len(records)} records. First record:", records[0] if records else None)
