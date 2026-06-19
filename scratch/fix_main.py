import re

with open("main.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix 1: get_sentiment_history
# Replace the `if history_df.empty:` block that generates mock data with raising HTTPException
sentiment_mock_pattern = re.compile(
    r'(if history_df\.empty:\s+import pandas as pd.*?)(else:\s+history_records = history_df\[)',
    re.DOTALL
)
content = sentiment_mock_pattern.sub(
    'if history_df.empty:\n            return APIResponse(status="success", data={"history": []}, message="No sentiment data available for this stock.")\n        else:\n            history_records = history_df[',
    content
)

# Fix 2: get_technical_indicators
# Replace `if not raw_klines or len(raw_klines) < 30:` block generating data
tech_mock_pattern = re.compile(
    r'(if not raw_klines or len\(raw_klines\) < 30:\s+logger\.warning.*?data_source = "synthetic_data"\s+)(else:\s+data_source = "eastmoney_api")',
    re.DOTALL
)
content = tech_mock_pattern.sub(
    'if not raw_klines or len(raw_klines) < 30:\n            raise HTTPException(status_code=500, detail="EastMoney API unavailable or returned insufficient real data.")\n        else:\n            data_source = "eastmoney_api"',
    content
)

# Fix 3: get_fund_flow_velocity
# Replace `except Exception as api_err:` fallback
fund_flow_mock_pattern = re.compile(
    r'(except Exception as api_err:\s+logger\.warning\(f"Eastmoney API query failed, using synthetic fund flow data: \{api_err\}"\)\s+# 高保真行情合成引擎\s+sector_data = \[.*?\])',
    re.DOTALL
)
content = fund_flow_mock_pattern.sub(
    'except Exception as api_err:\n            raise HTTPException(status_code=500, detail=f"Failed to fetch real fund flow data: {api_err}")',
    content
)

# Fix 3b: target fallback
target_mock_pattern = re.compile(
    r'(if not target:\s+# 动态生成任意输入代码的兜底数据\s+target = \{.*?change_pct": 1\.25\s+\})',
    re.DOTALL
)
content = target_mock_pattern.sub(
    'if not target:\n            raise HTTPException(status_code=404, detail=f"Sector data not found for {sector_code}")',
    content
)

# Fix 4: get_kline_data
# Replace `if not klines:` synthetic generation
kline_mock_pattern = re.compile(
    r'(if not klines:\s+logger\.warning\(f"东方财富API不可用且未获取到备份数据，启动本地高保真模拟K线生成器.*?\]\s+return APIResponse)',
    re.DOTALL
)
# Wait, this regex might be tricky. Let's just do a simpler sub based on the warning string up to `return APIResponse`
content = re.sub(
    r'if not klines:\s+logger\.warning\(f"东方财富API不可用且未获取到备份数据，启动本地高保真模拟K线生成器: \{stock_code\}"\).*?(return APIResponse)',
    r'if not klines:\n            raise HTTPException(status_code=500, detail="EastMoney API unavailable or returned empty data.")\n\n        \1',
    content,
    flags=re.DOTALL
)

with open("main.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Cleaned up main.py")
