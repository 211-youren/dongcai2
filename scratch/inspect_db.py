import sqlite3
import pandas as pd
from pathlib import Path

db_path = Path("data/sentiment_data.db")
if not db_path.exists():
    print("Database does not exist!")
else:
    conn = sqlite3.connect(str(db_path))
    tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn)
    print("Tables in DB:", tables)
    for table in tables['name']:
        count = pd.read_sql(f"SELECT COUNT(*) as count FROM {table};", conn).iloc[0]['count']
        print(f"Table {table} count: {count}")
        if count > 0:
            sample = pd.read_sql(f"SELECT * FROM {table} LIMIT 5;", conn)
            print(f"Sample from {table}:\n", sample)
            min_date = pd.read_sql(f"SELECT MIN(timestamp) as min_ts FROM {table};", conn).iloc[0]['min_ts']
            max_date = pd.read_sql(f"SELECT MAX(timestamp) as max_ts FROM {table};", conn).iloc[0]['max_ts']
            print(f"Table {table} date range: {min_date} to {max_date}")
    conn.close()
