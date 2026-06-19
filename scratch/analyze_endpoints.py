import re

with open("main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

print("=== Simple Regex route matching in main.py ===")
for i, line in enumerate(lines):
    # 匹配含有 @app.get, @app.post, @router.get 等的行
    if re.search(r'@(app|router)\.(get|post|put|delete)', line):
        print(f"Line {i+1}: {line.strip()}")
        # 顺便打印下一行的函数定义
        next_idx = i + 1
        while next_idx < len(lines):
            next_line = lines[next_idx].strip()
            if next_line.startswith("def ") or next_line.startswith("async def "):
                print(f"       -> {next_line}")
                break
            next_idx += 1
