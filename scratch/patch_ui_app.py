import re

with open("ui_app.py", "r", encoding="utf-8") as f:
    content = f.read()

# Fix the FundamentalCollector call in ui_app.py to format stock_code
replacement = """
        try:
            from collectors.eastmoney_api import FundamentalCollector
            fc = FundamentalCollector()
            
            # format stock code with market suffix
            formatted_code = stock_code
            if "." not in formatted_code:
                if formatted_code.startswith("6"):
                    formatted_code += ".SH"
                elif formatted_code.startswith("0") or formatted_code.startswith("3"):
                    formatted_code += ".SZ"
                elif formatted_code.startswith("8") or formatted_code.startswith("4"):
                    formatted_code += ".BJ"
            
            reports = fc.get_financial_reports(formatted_code)
            if reports:
"""

content = content.replace(
"""        try:
            from collectors.eastmoney_api import FundamentalCollector
            fc = FundamentalCollector()
            reports = fc.get_financial_reports(stock_code)
            if reports:""", replacement)

with open("ui_app.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Patched ui_app.py fundamental call")
