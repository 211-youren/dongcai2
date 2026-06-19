import os
import sys
from pathlib import Path

# Add project root to python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from collectors.miaoxiang_client import MiaoXiangClient

client = MiaoXiangClient()
if not client.is_available:
    print("MiaoXiang API Key is not configured in environment.")
    sys.exit(1)

print("Fetching stock overview for 600519...")
overview = client.get_stock_overview("600519")

print("\n=== Raw MiaoXiang Data ===")
import json
print(json.dumps(overview, indent=2, ensure_ascii=False))

# Let's test the extractor logic
def extract_fundamental_value(fundamental_data, keywords):
    for category in ["basic", "valuation", "financial", "capital_flow"]:
        cat_data = fundamental_data.get(category, {})
        if not cat_data.get("available"):
            continue
        tables = cat_data.get("data") or []
        for table in tables:
            columns = table.get("columns") or []
            data_rows = table.get("data") or []
            if not columns or not data_rows:
                continue
            first_row = data_rows[0]
            for col_name in columns:
                if any(kw in col_name.upper() for kw in keywords):
                    val = first_row.get(col_name)
                    if val is None:
                        # case-insensitive match
                        for r_key, r_val in first_row.items():
                            if r_key.upper() == col_name.upper():
                                val = r_val
                                break
                    if val is not None:
                        val_str = str(val).strip()
                        if val_str.endswith("%"):
                            val_str = val_str[:-1].strip()
                        return val_str
    return None

fundamental_raw = overview.get("miaoxiang", {})
roe = extract_fundamental_value(fundamental_raw, ["ROE", "净资产收益率"])
pe = extract_fundamental_value(fundamental_raw, ["PE", "市盈率"])
pb = extract_fundamental_value(fundamental_raw, ["PB", "市净率"])
net_profit_margin = extract_fundamental_value(fundamental_raw, ["净利润率", "净利率", "毛利率"])
asset_turnover = extract_fundamental_value(fundamental_raw, ["资产周转", "周转率"])
equity_multiplier = extract_fundamental_value(fundamental_raw, ["权益乘数"])

print("\n=== Extracted Real Fundamentals ===")
print("ROE:", roe)
print("PE:", pe)
print("PB:", pb)
print("Net Profit Margin:", net_profit_margin)
print("Asset Turnover:", asset_turnover)
print("Equity Multiplier:", equity_multiplier)
