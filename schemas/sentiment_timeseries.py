"""
Sentiment Time Series Schema (Pydantic V2)
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class SentimentTrend(str, Enum):
    RISING = "rising"
    FALLING = "falling"
    STABLE = "stable"
    VOLATILE = "volatile"


class AnomalyType(str, Enum):
    SPIKE = "spike"
    DROP = "drop"
    REVERSAL = "reversal"
    DIVERGENCE = "divergence"


class StockSentimentRecord(BaseModel):
    id: Optional[int] = Field(default=None)
    stock_code: str = Field(..., pattern=r'^\d{6}$')
    timestamp: datetime = Field(...)
    avg_sentiment_score: float = Field(..., ge=-1.0, le=1.0)
    bullish_ratio: float = Field(..., ge=0.0, le=1.0)
    bearish_ratio: float = Field(..., ge=0.0, le=1.0)
    neutral_ratio: float = Field(..., ge=0.0, le=1.0)
    total_posts: int = Field(..., ge=0)
    
    @field_validator('neutral_ratio')
    @classmethod
    def validate_neutral_ratio(cls, v, info):
        if 'bullish_ratio' in info.data and 'bearish_ratio' in info.data:
            calculated = round(1.0 - info.data['bullish_ratio'] - info.data['bearish_ratio'], 4)
            if abs(v - calculated) > 0.01:
                return calculated
        return max(0.0, min(1.0, v))
    
    class Config:
        from_attributes = True


class SentimentIndicators(BaseModel):
    stock_code: str = Field(...)
    timestamp: datetime = Field(...)
    raw_score: float = Field(...)
    ma_3: Optional[float] = Field(None)
    ma_5: Optional[float] = Field(None)
    ma_10: Optional[float] = Field(None)
    ma_20: Optional[float] = Field(None)
    momentum_1d: Optional[float] = Field(None)
    momentum_3d: Optional[float] = Field(None)
    momentum_5d: Optional[float] = Field(None)
    trend: Optional[SentimentTrend] = Field(None)
    trend_strength: Optional[float] = Field(None, ge=0.0, le=1.0)
    is_anomaly: bool = Field(False)
    anomaly_type: Optional[AnomalyType] = Field(None)
    anomaly_score: Optional[float] = Field(None, ge=0.0, le=1.0)
    signal: Optional[str] = Field(None)
    signal_strength: Optional[float] = Field(None, ge=0.0, le=1.0)


class SentimentTimeSeries(BaseModel):
    stock_code: str = Field(...)
    records: List[StockSentimentRecord] = Field(...)
    indicators: List[SentimentIndicators] = Field(default_factory=list)
    
    @property
    def record_count(self) -> int:
        return len(self.records)
    
    @property
    def date_range(self) -> tuple:
        if not self.records:
            return (None, None)
        timestamps = [r.timestamp for r in self.records]
        return (min(timestamps), max(timestamps))
    
    @property
    def avg_score(self) -> float:
        if not self.records:
            return 0.0
        scores = [r.avg_sentiment_score for r in self.records]
        return sum(scores) / len(scores)
    
    def get_latest_record(self) -> Optional[StockSentimentRecord]:
        if not self.records:
            return None
        return sorted(self.records, key=lambda x: x.timestamp)[-1]
    
    def get_summary_stats(self) -> Dict[str, Any]:
        if not self.records:
            return {}
        
        scores = [r.avg_sentiment_score for r in self.records]
        n = len(scores)
        mean = sum(scores) / n
        
        return {
            'stock_code': self.stock_code,
            'total_records': n,
            'avg_score': mean,
            'max_score': max(scores),
            'min_score': min(scores),
            'std_dev': (sum((s - mean)**2 for s in scores) / n)**0.5 if n > 1 else 0,
            'date_range': f"{self.date_range[0]} ~ {self.date_range[1]}"
        }


CREATE_SENTIMENT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS stock_sentiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stock_code VARCHAR(10) NOT NULL,
    timestamp DATETIME NOT NULL,
    avg_sentiment_score REAL NOT NULL,
    bullish_ratio REAL NOT NULL,
    bearish_ratio REAL NOT NULL,
    neutral_ratio REAL DEFAULT 0.0,
    total_posts INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_stock_sentiments_timestamp 
ON stock_sentiments (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_stock_sentiments_code 
ON stock_sentiments (stock_code);

CREATE UNIQUE INDEX IF NOT EXISTS idx_stock_sentiments_code_time 
ON stock_sentiments (stock_code, timestamp DESC);
"""

CONVERT_TO_HYPERTABLE_SQL = """
SELECT create_hypertable('stock_sentiments', 'timestamp', 
                       chunk_time_interval => INTERVAL '1 day',
                       if_not_exists => TRUE);
"""


__all__ = [
    'StockSentimentRecord',
    'SentimentIndicators', 
    'SentimentTimeSeries',
    'SentimentTrend',
    'AnomalyType',
    'CREATE_SENTIMENT_TABLE_SQL',
    'CONVERT_TO_HYPERTABLE_SQL',
]
