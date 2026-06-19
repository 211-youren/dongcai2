import sqlite3

conn = sqlite3.connect("data/local_quant.db")
cursor = conn.cursor()

cursor.execute("SELECT * FROM stock_basic WHERE ts_code = '600519.SH' OR symbol = '600519';")
row = cursor.fetchone()
print("600519 stock_basic row:", row)

# If it is not found, let's search for any row
cursor.execute("SELECT * FROM stock_basic LIMIT 5;")
rows = cursor.fetchall()
print("\nFirst 5 stock_basic rows:")
for r in rows:
    print("  ", r)

conn.close()
