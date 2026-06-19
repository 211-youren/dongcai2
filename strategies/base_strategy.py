"""
Multi-Factor Composite Strategy Base Class
==========================================

Supports:
- Technical indicators (RSRS, MA, Momentum)
- Sentiment factors (Sentiment MA/Momentum from LLM)
- Fundamental factors (DuPont, Fund Flow)
- Custom signal generation logic

Usage:
    from strategies.base_strategy import BaseStrategy
    
    class MyStrategy(BaseStrategy):
        def generate_signals(self, df):
            # Your logic here
            return signals
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class Signal(Enum):
    BUY = 1
    SELL = -1
    HOLD = 0


@dataclass
class StrategySignal:
    timestamp: pd.Timestamp
    signal: Signal
    strength: float  # 0.0 to 1.0
    reason: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'timestamp': self.timestamp,
            'signal': self.signal.value,
            'strength': self.strength,
            'reason': self.reason
        }


class BaseStrategy(ABC):
    """
    Abstract base class for trading strategies
    
    All custom strategies should inherit from this class and implement
    the generate_signals() method.
    """
    
    def __init__(
        self,
        name: str = "BaseStrategy",
        params: Dict[str, Any] = None,
        buy_threshold: float = 0.3,
        sell_threshold: float = -0.3
    ):
        self.name = name
        self.params = params or {}
        self.buy_threshold = buy_threshold
        self.sell_threshold = sell_threshold
        self.signals: List[StrategySignal] = []
        
        # Price-based risk controls
        self.price_stop_loss = self.params.get('price_stop_loss', 0.0)
        self.price_take_profit = self.params.get('price_take_profit', 0.0)
        
        logger.info(f"Strategy initialized: {name} | Params: {params} | PriceSL: {self.price_stop_loss} | PriceTP: {self.price_take_profit}")
    
    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Generate trading signals based on input DataFrame
        
        Args:
            df: DataFrame containing all required factors/columns
        
        Returns:
            DataFrame with additional columns:
            - 'signal': 1 (BUY), -1 (SELL), 0 (HOLD)
            - 'position': 1 or 0 (for backtesting)
            - 'signal_strength': 0.0 to 1.0
        """
        pass
    
    def validate_inputs(self, df: pd.DataFrame, required_cols: List[str]) -> bool:
        """Validate that DataFrame contains all required columns"""
        missing = set(required_cols) - set(df.columns)
        if missing:
            logger.error(f"Missing required columns: {missing}")
            raise ValueError(f"Missing columns: {missing}")
        return True

    def _apply_position_with_stop_loss(
        self, 
        df: pd.DataFrame, 
        buy_mask: pd.Series, 
        sell_mask: pd.Series
    ) -> pd.DataFrame:
        """
        Apply position management row-by-row, supporting price-based stop-loss/take-profit.
        """
        df = df.copy()
        
        signals = np.zeros(len(df), dtype=int)
        positions = np.zeros(len(df), dtype=int)
        
        position = 0
        entry_price = None
        
        closes = df['close'].values
        buy_arr = buy_mask.values
        sell_arr = sell_mask.values
        
        for i in range(len(df)):
            close_price = closes[i]
            
            # Position held during day i (pre-trade)
            positions[i] = position
            
            # Check for stop-loss or take-profit exit during day i
            triggered_exit = False
            if position == 1 and entry_price is not None:
                # Stop loss
                if self.price_stop_loss > 0 and close_price <= entry_price * (1 - self.price_stop_loss):
                    triggered_exit = True
                # Take profit
                elif self.price_take_profit > 0 and close_price >= entry_price * (1 + self.price_take_profit):
                    triggered_exit = True
            
            # Decide state of position for next day (day i+1)
            if position == 0:
                if buy_arr[i]:
                    position = 1
                    entry_price = close_price
                    signals[i] = 1
            else: # position == 1
                if sell_arr[i] or triggered_exit:
                    position = 0
                    entry_price = None
                    signals[i] = -1
        
        df['signal'] = signals
        df['position'] = positions
        
        return df
    
    def _apply_signal_logic(
        self, 
        df: pd.DataFrame, 
        score_col: str,
        buy_cond: Optional[pd.Series] = None,
        sell_cond: Optional[pd.Series] = None
    ) -> pd.DataFrame:
        """
        Apply standard buy/sell/hold logic based on score column
        
        Args:
            df: Input DataFrame
            score_col: Column name containing strategy score (-1 to 1)
            buy_cond: Additional buy condition (optional)
            sell_cond: Additional sell condition (optional)
        
        Returns:
            DataFrame with signal, position, signal_strength columns
        """
        df = df.copy()
        
        score = df[score_col].fillna(0)
        
        if buy_cond is not None:
            buy_mask = (score > self.buy_threshold) & buy_cond
        else:
            buy_mask = score > self.buy_threshold
            
        if sell_cond is not None:
            sell_mask = (score < self.sell_threshold) | (sell_cond & (score < 0))
        else:
            sell_mask = score < self.sell_threshold
        
        # Apply row-by-row position logic with stop loss
        df = self._apply_position_with_stop_loss(df, buy_mask, sell_mask)
        
        df['signal_strength'] = abs(score).clip(upper=1.0)
        
        return df
    
    def get_signal_history(self) -> List[Dict[str, Any]]:
        """Return all generated signals as list of dicts"""
        return [s.to_dict() for s in self.signals]
    
    def summary(self) -> Dict[str, Any]:
        """Return strategy configuration summary"""
        return {
            'name': self.name,
            'params': self.params,
            'buy_threshold': self.buy_threshold,
            'sell_threshold': self.sell_threshold,
            'total_signals': len(self.signals),
            'buy_signals': sum(1 for s in self.signals if s.signal == Signal.BUY),
            'sell_signals': sum(1 for s in self.signals if s.signal == Signal.SELL)
        }
