"""
Sentiment Data Storage Service
"""

import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

import pandas as pd
from loguru import logger

from schemas.sentiment_timeseries import (
    StockSentimentRecord,
    CREATE_SENTIMENT_TABLE_SQL,
)


class SentimentStorage:
    
    def __init__(self, db_path: str = "data/sentiment_data.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self.conn = None
        self._connect()
        self._init_db()
        
        logger.info(f"SentimentStorage initialized | DB: {self.db_path}")
    
    def _connect(self):
        try:
            self.conn = sqlite3.connect(
                str(self.db_path),
                detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
            )
            self.conn.row_factory = sqlite3.Row
            
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise
    
    def _init_db(self):
        if not self.conn:
            return
        
        cursor = self.conn.cursor()
        
        try:
            cursor.executescript(CREATE_SENTIMENT_TABLE_SQL)
            self.conn.commit()
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
        finally:
            cursor.close()
    
    def save_analysis_result(self, analysis_result: Dict[str, Any]) -> bool:
        if not analysis_result or 'stock_code' not in analysis_result:
            return False
        
        try:
            record = StockSentimentRecord(
                stock_code=analysis_result['stock_code'],
                timestamp=datetime.now(),
                avg_sentiment_score=analysis_result.get('average_score', 0.0),
                bullish_ratio=analysis_result.get('bullish_ratio', 0.0),
                bearish_ratio=analysis_result.get('bearish_ratio', 0.0),
                neutral_ratio=analysis_result.get('neutral_ratio', 0.0),
                total_posts=analysis_result.get('total_posts', 0)
            )
            
            return self.save_record(record)
            
        except Exception as e:
            logger.error(f"Failed to save analysis result: {e}")
            return False
    
    def save_record(self, record: StockSentimentRecord) -> bool:
        if not self.conn:
            return False
        
        sql = """
        INSERT OR REPLACE INTO stock_sentiments 
        (stock_code, timestamp, avg_sentiment_score, bullish_ratio, 
         bearish_ratio, neutral_ratio, total_posts)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql, (
                record.stock_code,
                record.timestamp.isoformat(),
                record.avg_sentiment_score,
                record.bullish_ratio,
                record.bearish_ratio,
                record.neutral_ratio,
                record.total_posts
            ))
            self.conn.commit()
            cursor.close()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to save record: {e}")
            return False
    
    def get_sentiment_history(
        self, 
        stock_code: str, 
        days: int = 30,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> pd.DataFrame:
        if not self.conn:
            return pd.DataFrame()
        
        if end_date is None:
            end_date = datetime.now()
        if start_date is None:
            start_date = end_date - timedelta(days=days)
        
        sql = """
        SELECT 
            id, stock_code, timestamp, avg_sentiment_score,
            bullish_ratio, bearish_ratio, neutral_ratio, total_posts, created_at
        FROM stock_sentiments
        WHERE stock_code = ?
          AND timestamp >= ?
          AND timestamp <= ?
        ORDER BY timestamp ASC
        """
        
        try:
            df = pd.read_sql_query(
                sql, 
                self.conn,
                params=(stock_code, start_date.isoformat(), end_date.isoformat()),
                parse_dates=['timestamp', 'created_at']
            )
            
            return df
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            return pd.DataFrame()
    
    def get_latest_record(self, stock_code: str) -> Optional[StockSentimentRecord]:
        if not self.conn:
            return None
        
        sql = """
        SELECT * FROM stock_sentiments
        WHERE stock_code = ?
        ORDER BY timestamp DESC
        LIMIT 1
        """
        
        try:
            cursor = self.conn.cursor()
            cursor.execute(sql, (stock_code,))
            row = cursor.fetchone()
            cursor.close()
            
            if row:
                return StockSentimentRecord(**dict(row))
            return None
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            return None
    
    def get_all_stocks(self) -> List[str]:
        if not self.conn:
            return []
        
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT DISTINCT stock_code FROM stock_sentiments ORDER BY stock_code")
            codes = [row[0] for row in cursor.fetchall()]
            cursor.close()
            return codes
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            return []
    
    def close(self):
        if self.conn:
            try:
                self.conn.close()
            except Exception as e:
                logger.warning(f"Error closing connection: {e}")
            finally:
                self.conn = None


def init_storage(db_path: str = "data/sentiment_data.db") -> SentimentStorage:
    return SentimentStorage(db_path)


__all__ = ['SentimentStorage', 'init_storage']
