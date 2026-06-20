import re

def find():
    with open("main.py", "r", encoding="utf-8") as f:
        content = f.read()
        
    routes = re.findall(r'@app\.(?:get|post|put|delete|patch)\("([^"]+)"', content)
    print("Routes in main.py:")
    for r in routes:
        print(r)
        
if __name__ == "__main__":
    find()
