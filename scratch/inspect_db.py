import sqlite3
import pandas as pd

def inspect():
    db_path = "data/sentiment_data.db"
    conn = sqlite3.connect(db_path)
    
    df = pd.read_sql_query("SELECT DISTINCT stock_code FROM stock_sentiments;", conn)
    print("Unique stock codes:")
    print(df)
    
    df_min_max = pd.read_sql_query("SELECT stock_code, MIN(timestamp), MAX(timestamp), COUNT(*) FROM stock_sentiments GROUP BY stock_code;", conn)
    print("\nMin/Max timestamp per stock:")
    print(df_min_max)
    
    # Check some raw values for 600519
    df_raw = pd.read_sql_query("SELECT * FROM stock_sentiments WHERE stock_code='600519' LIMIT 20;", conn)
    print("\nFirst 20 records of 600519:")
    print(df_raw.to_string())
    
    conn.close()

if __name__ == "__main__":
    inspect()
