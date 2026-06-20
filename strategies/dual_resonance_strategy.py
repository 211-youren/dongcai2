"""
Dual-Resonance Strategy: RSRS + Sentiment Fusion
================================================

Strategy Logic:
  BUY Signal (Multi-factor confirmation):
    - Sector RSRS_Score > 1.0 (sector uptrend)
    - Individual stock sentiment_ma5 > 0 (retail sentiment warming)
    - sentiment_momentum_1d > 0 (positive acceleration)
    
  SELL Signal (Risk control):
    - sentiment_ma5 < -0.5 (severe panic detected by LLM)
    - OR any single factor triggers stop-loss
    
Factors Used:
  1. Technical: RSRS Score (from sector_analysis/rsrs_model.py)
  2. Sentiment: Sentiment MA5, Momentum (from utils/math_utils.py)
  3. Optional: Fund flow velocity, DuPont fundamentals
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, Optional
import logging

from strategies.base_strategy import BaseStrategy, Signal, StrategySignal

logger = logging.getLogger(__name__)


class DualResonanceStrategy(BaseStrategy):
    """
    Multi-factor strategy combining:
    - RSRS technical indicator (sector momentum)
    - AI sentiment indicators (market psychology)
    
    Implements "dual-click" resonance logic where multiple
    factors must align to generate strong signals.
    """
    
    def __init__(
        self,
        rsrs_threshold: float = 1.0,
        sentiment_ma_threshold: float = 0.0,
        sentiment_stop_loss: float = -0.5,
        momentum_threshold: float = 0.0,
        weight_rsrs: float = 0.35,
        weight_sentiment: float = 0.40,
        weight_momentum: float = 0.25,
        price_stop_loss: float = 0.0,
        price_take_profit: float = 0.0
    ):
        """
        Initialize Dual-Resonance Strategy
        
        Args:
            rsrs_threshold: Minimum RSRS score for sector strength
            sentiment_ma_threshold: Minimum sentiment MA for buy signal
            sentiment_stop_loss: Stop-loss threshold for sentiment MA
            momentum_threshold: Minimum momentum for buy confirmation
            weight_rsrs: Weight for RSRS factor in composite score
            weight_sentiment: Weight for sentiment factor
            weight_momentum: Weight for momentum factor
            price_stop_loss: Price-based stop-loss percentage (e.g. 0.05 for 5%)
            price_take_profit: Price-based take-profit percentage (e.g. 0.15 for 15%)
        """
        super().__init__(
            name="DualResonance_RSRS_Sentiment",
            params={
                'rsrs_threshold': rsrs_threshold,
                'sentiment_ma_threshold': sentiment_ma_threshold,
                'sentiment_stop_loss': sentiment_stop_loss,
                'momentum_threshold': momentum_threshold,
                'price_stop_loss': price_stop_loss,
                'price_take_profit': price_take_profit,
                'weights': {
                    'rsrs': weight_rsrs,
                    'sentiment': weight_sentiment,
                    'momentum': weight_momentum
                }
            }
        )
        
        self.rsrs_threshold = rsrs_threshold
        self.sentiment_ma_threshold = sentiment_ma_threshold
        self.sentiment_stop_loss = sentiment_stop_loss
        self.momentum_threshold = momentum_threshold
        
        self.w_rsrs = weight_rsrs
        self.w_sentiment = weight_sentiment
        self.w_momentum = weight_momentum
    
    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Generate trading signals using dual-resonance logic
        
        Required columns in df:
        - 'close' or 'return_': Price data for returns calculation
        - 'rsrs_score' (optional): RSRS indicator value
        - 'sentiment_ma5' or 'avg_sentiment_score': Sentiment moving average
        - 'sentiment_momentum' or 'sentiment_momentum_1d': Sentiment momentum
        
        Returns:
            DataFrame with added columns:
            - 'signal': 1 (BUY), -1 (SELL), 0 (HOLD)
            - 'position': 1 or 0
            - 'composite_score': Weighted multi-factor score
            - 'factor_rsrs': Normalized RSRS factor (-1 to 1)
            - 'factor_sentiment': Normalized sentiment factor (-1 to 1)
            - 'factor_momentum': Normalized momentum factor (-1 to 1)
        """
        
        required_cols = ['close', 'timestamp']
        
        has_rsrs = 'rsrs_score' in df.columns
        has_sentiment = any(col in df.columns for col in ['sentiment_ma5', 'avg_sentiment_score'])
        has_momentum = any(col in df.columns for col in ['sentiment_momentum', 'sentiment_momentum_1d'])
        
        if not (has_sentiment):
            raise ValueError("DataFrame must contain at least sentiment column (sentiment_ma5 or avg_sentiment_score)")
        
        self.validate_inputs(df, required_cols)
        
        df = df.copy()
        
        # Step 1: Calculate daily returns
        df['return_'] = df['close'].pct_change()
        
        # Step 2: Normalize each factor to [-1, 1] scale
        df = self._normalize_factors(df, has_rsrs, has_sentiment, has_momentum)
        
        # Step 3: Calculate composite weighted score
        df['composite_score'] = (
            df['factor_rsrs'] * self.w_rsrs +
            df['factor_sentiment'] * self.w_sentiment +
            df['factor_momentum'] * self.w_momentum
        )
        
        # Step 4: Apply dual-resonance signal logic
        df = self._apply_dual_resonance_logic(df)
        
        # Step 5: Record signals for analysis
        self._record_signals(df)
        
        logger.info(f"Generated {len(df)} signals | Buy: {(df['signal']==1).sum()} | Sell: {(df['signal']==-1).sum()}")
        
        return df
    
    def _normalize_factors(
        self, 
        df: pd.DataFrame,
        has_rsrs: bool,
        has_sentiment: bool,
        has_momentum: bool
    ) -> pd.DataFrame:
        """Normalize all factors to [-1, 1] scale"""
        
        # RSRS Factor (if available)
        if has_rsrs:
            rsrs = df['rsrs_score'].fillna(0)
            df['factor_rsrs'] = np.tanh(rsrs / 2.0)  # Scale roughly to [-1, 1]
        else:
            df['factor_rsrs'] = 0.0
        
        # Sentiment Factor (MA5 or raw score)
        if 'sentiment_ma5' in df.columns:
            sentiment = df['sentiment_ma5'].fillna(0)
        elif 'avg_sentiment_score' in df.columns:
            sentiment = df['avg_sentiment_score'].fillna(0)
        else:
            sentiment = pd.Series(0, index=df.index)
        
        df['factor_sentiment'] = sentiment.clip(-1.0, 1.0)
        
        # Momentum Factor
        if 'sentiment_momentum' in df.columns:
            momentum = df['sentiment_momentum'].fillna(0)
        elif 'sentiment_momentum_1d' in df.columns:
            momentum = df['sentiment_momentum_1d'].fillna(0)
        else:
            momentum = pd.Series(0, index=df.index)
        
        df['factor_momentum'] = np.tanh(momentum * 10)  # Amplify and clip to [-1, 1]
        
        return df
    
    def _apply_dual_resonance_logic(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply dual-resonance buy/sell logic
        
        BUY conditions (must satisfy MULTIPLE factors):
        - Primary: sentiment_ma > threshold AND momentum > 0
        - Secondary (strengthens): rsrs_score > 1.0
        
        SELL conditions (ANY triggers sell):
        - Risk control: sentiment_ma < stop_loss (panic detection)
        - OR: strong negative momentum with negative sentiment
        """
        
        sentiment = df['factor_sentiment']
        momentum = df['factor_momentum']
        rsrs = df['factor_rsrs']
        
        # Buy signal: Sentiment warming + positive momentum (+ optional RSRS confirmation)
        basic_buy = (sentiment > self.sentiment_ma_threshold) & (momentum > self.momentum_threshold)
        
        # 智能判定：如果数据中不含 RSRS 因子（例如未勾选该因子），则自动跳过 RSRS 判定防线，避免阻碍交易信号生成
        has_rsrs = 'rsrs_score' in df.columns
        if has_rsrs:
            rsrs_confirmation = rsrs > np.tanh(self.rsrs_threshold / 2.0)
        else:
            rsrs_confirmation = True
            
        # AI Offline signal hybrid filtering (BUY must align with ai_signal == 'BUY')
        ai_buy_mask = pd.Series(True, index=df.index)
        if 'ai_signal' in df.columns:
            db_has_buys = (df['ai_signal'] == 'BUY').any()
            if db_has_buys:
                ai_buy_mask = (df['ai_signal'] == 'BUY')
        
        # Strong buy: Both sentiment and RSRS confirm (if RSRS is active) + AI confirmation
        strong_buy = basic_buy & rsrs_confirmation & ai_buy_mask
        
        # Sell signal: Stop loss on severe negative sentiment
        stop_loss = sentiment < self.sentiment_stop_loss
        
        # Additional sell: Strong negative momentum with negative sentiment
        momentum_sell = (momentum < -0.3) & (sentiment < -0.2)
        
        # AI Offline signal hybrid selling (SELL if ai_signal == 'SELL')
        ai_sell_mask = pd.Series(False, index=df.index)
        if 'ai_signal' in df.columns:
            ai_sell_mask = (df['ai_signal'] == 'SELL')
        
        # Combine sell conditions
        sell_signal = stop_loss | momentum_sell | ai_sell_mask
        
        # Apply row-by-row position logic with stop loss
        df = self._apply_position_with_stop_loss(df, strong_buy, sell_signal)
        
        return df
    
    def _record_signals(self, df: pd.DataFrame):
        """Record significant signals for later analysis"""
        self.signals = []
        
        for idx, row in df.iterrows():
            if row['signal'] == 1:
                reason = f"BUY | Sent:{row['factor_sentiment']:.2f} Mom:{row['factor_momentum']:.2f} RSRS:{row['factor_rsrs']:.2f}"
                self.signals.append(StrategySignal(
                    timestamp=row['timestamp'],
                    signal=Signal.BUY,
                    strength=abs(row['composite_score']),
                    reason=reason
                ))
            elif row['signal'] == -1:
                reason = f"SELL | Sent:{row['factor_sentiment']:.2f} (stop-loss)" if row['factor_sentiment'] < self.sentiment_stop_loss else f"SELL | Mom:{row['factor_momentum']:.2f}"
                self.signals.append(StrategySignal(
                    timestamp=row['timestamp'],
                    signal=Signal.SELL,
                    strength=abs(row['composite_score']),
                    reason=reason
                ))
    
    def get_factor_exposure(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Analyze current factor exposures"""
        latest = df.iloc[-1]
        
        return {
            'timestamp': latest.get('timestamp'),
            'composite_score': latest.get('composite_score', 0),
            'exposures': {
                'rsrs': {
                    'value': latest.get('factor_rsrs', 0),
                    'weight': self.w_rsrs,
                    'contribution': latest.get('factor_rsrs', 0) * self.w_rsrs
                },
                'sentiment': {
                    'value': latest.get('factor_sentiment', 0),
                    'weight': self.w_sentiment,
                    'contribution': latest.get('factor_sentiment', 0) * self.w_sentiment
                },
                'momentum': {
                    'value': latest.get('factor_momentum', 0),
                    'weight': self.w_momentum,
                    'contribution': latest.get('factor_momentum', 0) * self.w_momentum
                }
            },
            'current_signal': 'BUY' if latest.get('signal') == 1 else ('SELL' if latest.get('signal') == -1 else 'HOLD')
        }


class SimpleSentimentStrategy(BaseStrategy):
    """
    Simplified sentiment-only strategy for testing/baseline
    Uses only sentiment MA and momentum without RSRS
    """
    
    def __init__(
        self,
        ma_window: int = 5,
        buy_threshold: float = 0.15,
        sell_threshold: float = -0.30,
        price_stop_loss: float = 0.0,
        price_take_profit: float = 0.0
    ):
        super().__init__(
            name="SimpleSentiment",
            params={
                'ma_window': ma_window,
                'buy_threshold': buy_threshold,
                'sell_threshold': sell_threshold,
                'price_stop_loss': price_stop_loss,
                'price_take_profit': price_take_profit
            },
            buy_threshold=buy_threshold,
            sell_threshold=sell_threshold
        )
        self.ma_window = ma_window
    
    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """Generate signals based purely on sentiment indicators"""
        
        required = ['timestamp', 'close']
        sentiment_col = None
        
        for col in ['sentiment_ma5', 'avg_sentiment_score']:
            if col in df.columns:
                sentiment_col = col
                break
        
        if not sentiment_col:
            raise ValueError("No sentiment column found")
        
        self.validate_inputs(df, required)
        
        df = df.copy()
        df['return_'] = df['close'].pct_change()
        
        # Use existing MA or calculate it
        if sentiment_col == 'avg_sentiment_score':
            df['sentiment_signal_ma'] = df[sentiment_col].rolling(
                window=self.ma_window, min_periods=1
            ).mean()
        else:
            df['sentiment_signal_ma'] = df[sentiment_col]
        
        # Apply standard signal logic
        df = self._apply_signal_logic(df, 'sentiment_signal_ma')
        
        # AI Offline signal hybrid filtering for SimpleSentiment
        if 'ai_signal' in df.columns:
            db_has_buys = (df['ai_signal'] == 'BUY').any()
            if db_has_buys:
                buy_mask = (df['signal'] == 1) & (df['ai_signal'] == 'BUY')
            else:
                buy_mask = (df['signal'] == 1)
                
            sell_mask = (df['signal'] == -1) | (df['ai_signal'] == 'SELL')
            
            # Recalculate signals and positions using hybrid masks
            df = self._apply_position_with_stop_loss(df, buy_mask, sell_mask)
            
        return df
