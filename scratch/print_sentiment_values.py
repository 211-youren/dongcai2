import pandas as pd
import numpy as np
import sys
sys.path.append('.')
from services.sentiment_storage import SentimentStorage
from pathlib import Path
from datetime import datetime

db_path = Path("data/sentiment_data.db")
storage = SentimentStorage(db_path=str(db_path))
sentiment_df = storage.get_sentiment_history(
    "600519",
    start_date=datetime(2025, 6, 2),
    end_date=datetime(2026, 6, 2)
)
storage.close()

print("Sentiment Score Describe:")
print(sentiment_df['avg_sentiment_score'].describe())

print("\nSentiment values below -0.2:")
print(sentiment_df[sentiment_df['avg_sentiment_score'] < -0.2][['timestamp', 'avg_sentiment_score']])
