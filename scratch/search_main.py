with open("main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()
    
found = False
for idx, line in enumerate(lines):
    if "paper_trading" in line or "review" in line or "market" in line:
        print(f"Line {idx+1}: {line.strip()}")
        found = True
        
if not found:
    print("No matching lines found.")
