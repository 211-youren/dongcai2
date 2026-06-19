import sqlite3

conn = sqlite3.connect("data/local_quant.db")
cursor = conn.cursor()

# List tables
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
print("Tables in local_quant.db:", [t[0] for t in tables])

for table in [t[0] for t in tables]:
    print(f"\nSchema of {table}:")
    cursor.execute(f"PRAGMA table_info({table});")
    info = cursor.fetchall()
    for col in info:
        print(f"  {col[1]} ({col[2]})")
        
    # Sample row
    cursor.execute(f"SELECT * FROM {table} LIMIT 1;")
    row = cursor.fetchone()
    print("  Sample row:", row)

conn.close()
