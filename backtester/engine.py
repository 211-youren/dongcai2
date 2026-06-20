"""
Vectorized Backtesting Engine
=============================

Lightweight Pandas-based backtesting engine optimized for:
- Daily/weekly/monthly frequency strategies
- Multi-factor signal execution
- Professional performance metrics calculation

Core Calculations:
  Position: position[t] ∈ {0, 1} (binary long/flat)
  Strategy Return: R_strategy[t] = position[t-1] × R_market[t]
  Equity Curve: Equity[t] = Equity[t-1] × (1 + R_strategy[t])
  
Performance Metrics:
  - Annualized Return
  - Sharpe Ratio (risk-adjusted)
  - Maximum Drawdown (peak-to-trough)
  - Win Rate & Profit/Loss Ratio
  - Calmar Ratio, Sortino Ratio, etc.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    """Container for complete backtest results"""
    
    # Input parameters
    strategy_name: str
    start_date: datetime
    end_date: datetime
    initial_capital: float = 100000.0
    
    # Time series data (DataFrame with all columns)
    equity_curve: pd.DataFrame = None
    
    # Performance metrics (dictionary)
    metrics: Dict[str, Any] = field(default_factory=dict)
    
    # Trade log
    trades: List[Dict[str, Any]] = field(default_factory=list)
    
    def summary(self) -> str:
        """Generate human-readable summary"""
        if not self.metrics:
            return "No results available"
        
        m = self.metrics
        
        lines = [
            f"\n{'='*70}",
            f"  BACKTEST RESULTS: {self.strategy_name}",
            f"{'='*70}",
            f"  Period: {self.start_date.strftime('%Y-%m-%d')} to {self.end_date.strftime('%Y-%m-%d')}",
            f"  Initial Capital: ${self.initial_capital:,.2f}",
            f"",
            f"  PERFORMANCE METRICS:",
            f"  {'-'*50}",
            f"  Total Return:      {m.get('total_return_pct', 0):.2f}%",
            f"  Annualized Return: {m.get('annualized_return', 0):.2f}%",
            f"  Volatility:         {m.get('volatility', 0):.2f}%",
            f"",
            f"  RISK METRICS:",
            f"  {'-'*50}",
            f"  Sharpe Ratio:       {m.get('sharpe_ratio', 0):.3f}",
            f"  Sortino Ratio:      {m.get('sortino_ratio', 0):.3f}",
            f"  Max Drawdown:       {m.get('max_drawdown_pct', 0):.2f}%",
            f"  Calmar Ratio:       {m.get('calmar_ratio', 0):.3f}",
            f"",
            f"  TRADE STATISTICS:",
            f"  {'-'*50}",
            f"  Total Trades:       {m.get('total_trades', 0)}",
            f"  Win Rate:           {m.get('win_rate', 0):.2f}%",
            f"  Profit/Loss Ratio:  {m.get('profit_loss_ratio', 0):.2f}",
            f"  Avg Holding Days:   {m.get('avg_holding_days', 0):.1f}",
            f"",
            f"  BENCHMARK COMPARISON:",
            f"  {'-'*50}",
            f"  Buy & Hold Return: {m.get('buy_hold_return_pct', 0):.2f}%",
            f"  Alpha:             {m.get('alpha', 0):.2f}%",
            f"  Beta:              {m.get('beta', 0):.3f}",
            f"{'='*70}\n"
        ]
        
        return '\n'.join(lines)


class VectorBacktester:
    """
    High-performance vectorized backtesting engine
    
    Uses Pandas vectorized operations for millisecond-level
    computation of multi-year backtests on daily data.
    
    Features:
    - Binary position management (long/flat)
    - Transaction cost modeling
    - Slippage simulation
    - Comprehensive performance analytics
    """
    
    def __init__(
        self,
        initial_capital: float = 100000.0,
        transaction_cost: float = 0.001,  # 0.1% per trade
        slippage: float = 0.0005,          # 0.05% slippage
        risk_free_rate: float = 0.03       # 3% annual risk-free rate
    ):
        """
        Initialize backtester
        
        Args:
            initial_capital: Starting capital ($)
            transaction_cost: Cost per trade as fraction (e.g., 0.001 = 0.1%)
            slippage: Slippage per trade as fraction
            risk_free_rate: Annual risk-free rate for Sharpe calculation
        """
        self.initial_capital = initial_capital
        self.transaction_cost = transaction_cost
        self.slippage = slippage
        self.risk_free_rate = risk_free_rate
        
        logger.info(f"Backtester initialized | Capital: ${initial_capital:,.2f} | TC: {transaction_cost:.4f}")
    
    def run(
        self,
        df: pd.DataFrame,
        strategy_name: str = "UnnamedStrategy",
        price_col: str = 'close',
        signal_col: str = 'signal'
    ) -> BacktestResult:
        """
        Execute vectorized backtest
        
        Args:
            df: DataFrame containing at minimum:
                - timestamp/datetime index
                - price_col: Price data (default 'close')
                - signal_col: Trading signals (+1=BUY, -1=SELL, 0=HOLD)
            
            strategy_name: Name for reporting
            price_col: Column name for prices
            signal_col: Column name for signals
            
        Returns:
            BacktestResult object with full analysis
        """
        
        required_cols = [price_col, signal_col]
        missing = set(required_cols) - set(df.columns)
        if missing:
            raise ValueError(f"Missing columns: {missing}")
        
        df = df.copy().reset_index(drop=False)
        
        if 'timestamp' not in df.columns and 'date' in df.columns:
            df['timestamp'] = df['date']
            
        # Preload AI signals from database if not present in input df (Phase 5 offline tagging integration)
        if 'ai_signal' not in df.columns:
            try:
                from infrastructure.database.connection_pool import db_manager
                import sqlalchemy as sa
                import asyncio
                
                # Resolve stock_code from strategy_name or check df columns
                stock_code = None
                if 'stock_code' in df.columns:
                    stock_code = df['stock_code'].iloc[0]
                elif '_' in strategy_name:
                    stock_code = strategy_name.split('_')[-1]
                
                if stock_code:
                    raw_code = stock_code.split('.')[0]
                    
                    async def fetch_ai_signals():
                        async with db_manager.get_session() as session:
                            query = sa.text("""
                                SELECT timestamp, ai_signal, ai_confidence 
                                FROM stock_klines 
                                WHERE stock_code = :stock_code
                            """)
                            res = await session.execute(query, {"stock_code": raw_code})
                            return res.fetchall()
                    
                    try:
                        loop = asyncio.get_event_loop()
                    except RuntimeError:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                    
                    if loop.is_running():
                        import nest_asyncio
                        nest_asyncio.apply()
                    rows = loop.run_until_complete(fetch_ai_signals())
                    
                    if rows:
                        ai_df = pd.DataFrame(rows, columns=['timestamp', 'ai_signal', 'ai_confidence'])
                        ai_df['date_key'] = pd.to_datetime(ai_df['timestamp']).dt.date
                        df['date_key'] = pd.to_datetime(df['timestamp']).dt.date
                        
                        # Merge AI signal columns on date
                        merged = pd.merge(df, ai_df[['date_key', 'ai_signal', 'ai_confidence']], on='date_key', how='left')
                        # Update df values
                        df['ai_signal'] = merged['ai_signal'].fillna('HOLD')
                        df['ai_confidence'] = merged['ai_confidence'].fillna(0.0)
                        df.drop(columns=['date_key'], errors='ignore', inplace=True)
                        logger.info(f"Loaded {len(ai_df)} AI signals from DB for stock {raw_code}")
                    else:
                        df['ai_signal'] = 'HOLD'
                        df['ai_confidence'] = 0.0
                else:
                    df['ai_signal'] = 'HOLD'
                    df['ai_confidence'] = 0.0
            except Exception as db_err:
                logger.warning(f"Could not load AI signal from database: {db_err}")
                df['ai_signal'] = 'HOLD'
                df['ai_confidence'] = 0.0
        
        # Apply the hybrid filtering on the signal column to ensure the AI signals take effect
        if 'ai_signal' in df.columns:
            ai_signal_arr = df['ai_signal'].values
            strategy_signal_arr = df[signal_col].values
            
            db_has_buys = (ai_signal_arr == 'BUY').any()
            if db_has_buys:
                # If there are any BUY signals from AI in the database, keep strategy BUYs only if confirmed by AI
                strategy_signal_arr = np.where((strategy_signal_arr == 1) & (ai_signal_arr != 'BUY'), 0, strategy_signal_arr)
            
            # If AI recommends SELL, force a SELL signal (-1)
            strategy_signal_arr = np.where(ai_signal_arr == 'SELL', -1, strategy_signal_arr)
            df[signal_col] = strategy_signal_arr
            
        # Step 1: Calculate market returns
        df['market_return'] = df[price_col].pct_change()
        
        # Step 2: Generate positions from signals (with ffill to hold position until sell signal)
        pos_series = pd.Series(index=df.index, dtype=float)
        pos_series.loc[df[signal_col] == 1] = 1.0
        pos_series.loc[df[signal_col] == -1] = 0.0
        
        # Fill initial value to 0 if the first row is NaN
        if pd.isna(pos_series.iloc[0]):
            pos_series.iloc[0] = 0.0
            
        # Forward fill the holding state so we hold the stock until a sell signal is triggered
        pos_series = pos_series.ffill().astype(int)
        
        # Shift by 1 day to avoid look-ahead bias (execute next day)
        df['position'] = pos_series.shift(1).fillna(0).astype(int)
        
        # Step 3: Calculate strategy returns (vectorized)
        df['strategy_return'] = df['position'] * df['market_return']
        
        # Step 4: Apply transaction costs
        df['trade_occurred'] = df['position'].diff().abs()
        df['transaction_costs'] = df['trade_occurred'] * (
            self.transaction_cost + self.slippage
        )
        df['net_return'] = df['strategy_return'] - df['transaction_costs']
        
        # Step 5: Build equity curve (cumulative returns)
        df['equity_curve'] = (1 + df['net_return']).cumprod() * self.initial_capital
        df['drawdown'] = df['equity_curve'] / df['equity_curve'].cummax() - 1
        
        # Step 6: Extract trade log
        trades = self._extract_trades(df)
        
        # Step 7: Calculate comprehensive metrics
        metrics = self._calculate_metrics(df, trades)
        
        # Create result object
        curve_cols = ['timestamp', price_col, 'market_return', 
                      'strategy_return', 'net_return',
                      'position', 'equity_curve', 'drawdown',
                      signal_col]
        if 'ai_signal' in df.columns:
            curve_cols.append('ai_signal')
        if 'ai_confidence' in df.columns:
            curve_cols.append('ai_confidence')

        result = BacktestResult(
            strategy_name=strategy_name,
            start_date=df['timestamp'].min(),
            end_date=df['timestamp'].max(),
            initial_capital=self.initial_capital,
            equity_curve=df[curve_cols].copy(),
            metrics=metrics,
            trades=trades
        )
        
        logger.info(f"Backtest complete | Return: {metrics.get('total_return_pct', 0):.2f}% | Sharpe: {metrics.get('sharpe_ratio', 0):.3f}")
        
        return result
    
    def _calculate_metrics(self, df: pd.DataFrame, trades: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Calculate all performance metrics"""
        
        # Basic return metrics
        total_return = df['equity_curve'].iloc[-1] / self.initial_capital - 1
        n_days = len(df)
        n_years = n_days / 252  # Trading days per year
        
        annualized_return = (1 + total_return) ** (1/n_years) - 1 if n_years > 0 else 0
        
        # Trade statistics (computed first for metrics safety)
        trade_changes = df['position'].diff()
        entries = trade_changes[trade_changes == 1]
        exits = trade_changes[trade_changes == -1]
        
        if trades is not None and len(trades) > 0:
            total_trades = len(trades)
        else:
            total_trades = len(entries)
            
        total_active_days = (df['position'] == 1).sum()
        
        # Volatility (annualized)
        volatility = df['net_return'].std() * np.sqrt(252) if total_active_days > 0 else 0.0
        
        # Risk-free rate (daily)
        rf_daily = self.risk_free_rate / 252
        
        # Sharpe Ratio & Sortino Ratio with absolute safety thresholds
        excess_returns = df['net_return'] - rf_daily
        
        if total_active_days == 0 or excess_returns.std() < 1e-6:
            sharpe_ratio = 0.0
            sortino_ratio = 0.0
        else:
            sharpe_ratio = excess_returns.mean() / excess_returns.std() * np.sqrt(252)
            
            # Sortino Ratio (downside deviation only)
            downside_returns = excess_returns[excess_returns < 0]
            downside_std = downside_returns.std() * np.sqrt(252) if len(downside_returns) > 0 else 1
            sortino_ratio = excess_returns.mean() / downside_std * np.sqrt(252) if downside_std > 1e-6 else 0
        
        # Maximum Drawdown
        max_drawdown = df['drawdown'].min()
        
        # Calmar Ratio (annualized return / max drawdown)
        calmar_ratio = annualized_return / abs(max_drawdown) if (max_drawdown != 0 and total_active_days > 0) else 0.0
        
        # Buy & Hold return (benchmark)
        buy_hold_return = df['close'].iloc[-1] / df['close'].iloc[0] - 1
        buy_hold_annual = (1 + buy_hold_return) ** (1/n_years) - 1 if n_years > 0 else 0
        
        # Alpha & Beta (vs benchmark)
        covariance = df[['net_return', 'market_return']].cov().iloc[0, 1] if total_active_days > 0 else 0.0
        market_var = df['market_return'].var()
        beta = covariance / market_var if (market_var > 0 and total_active_days > 0) else 0.0
        alpha = annualized_return - (rf_daily * 252 + beta * (df['market_return'].mean() * 252 - rf_daily * 252)) if total_active_days > 0 else 0.0
        
        # Win rate (percentage of trades that are profitable)
        if trades is not None and len(trades) > 0:
            winning_trades = [t for t in trades if t.get('pnl_pct', 0) > 0]
            win_rate = (len(winning_trades) / len(trades) * 100)
        else:
            winning_days = (df['net_return'][df['position'] == 1] > 0).sum()
            win_rate = (winning_days / total_active_days * 100) if total_active_days > 0 else 0.0
        
        # Profit/Loss ratio
        avg_win = df['net_return'][df['net_return'] > 0].mean() if (df['net_return'] > 0).any() else 0.0
        avg_loss = abs(df['net_return'][df['net_return'] < 0].mean()) if (df['net_return'] < 0).any() else 1.0
        profit_loss_ratio = avg_win / avg_loss if (avg_loss > 0 and total_active_days > 0) else 0.0
        
        # Average holding period
        position_groups = (df['position'] != df['position'].shift()).cumsum()
        avg_holding_days = df.groupby(position_groups)['position'].sum().mean() if len(position_groups.unique()) > 1 else 0.0
        
        metrics = {
            # Returns
            'total_return': total_return,
            'total_return_pct': total_return * 100,
            'annualized_return': annualized_return,
            'annualized_return_pct': annualized_return * 100,
            
            # Risk
            'volatility': volatility,
            'volatility_pct': volatility * 100,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'max_drawdown': max_drawdown,
            'max_drawdown_pct': max_drawdown * 100,
            'calmar_ratio': calmar_ratio,
            
            # Benchmark
            'buy_hold_return': buy_hold_return,
            'buy_hold_return_pct': buy_hold_return * 100,
            'alpha': alpha,
            'alpha_pct': alpha * 100,
            'beta': beta,
            
            # Trades
            'total_trades': total_trades,
            'win_rate': win_rate,
            'profit_loss_ratio': profit_loss_ratio,
            'avg_holding_days': avg_holding_days,
            
            # Additional info
            'total_days': n_days,
            'active_days_pct': (total_active_days / n_days * 100) if n_days > 0 else 0
        }
        
        return metrics
    
    def _extract_trades(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Extract individual trade details"""
        
        trades = []
        position = 0
        entry_idx = None
        entry_price = None
        
        for idx, row in df.iterrows():
            new_position = row['position']
            
            # Entry detected
            if new_position == 1 and position == 0:
                entry_idx = idx
                entry_price = row['close']
                position = 1
                
            # Exit detected
            elif new_position == 0 and position == 1:
                exit_price = row['close']
                
                if entry_price is not None:
                    pnl_pct = (exit_price - entry_price) / entry_price * 100
                    
                    trades.append({
                        'entry_date': df.iloc[entry_idx]['timestamp'],
                        'exit_date': row['timestamp'],
                        'entry_price': entry_price,
                        'exit_price': exit_price,
                        'pnl_pct': round(pnl_pct, 2),
                        'holding_days': idx - entry_idx,
                        'type': 'WIN' if pnl_pct > 0 else 'LOSS'
                    })
                
                position = 0
                entry_idx = None
                entry_price = None
        
        # Handle open position at end
        if position == 1 and entry_price is not None:
            last_row = df.iloc[-1]
            pnl_pct = (last_row['close'] - entry_price) / entry_price * 100
            
            trades.append({
                'entry_date': df.iloc[entry_idx]['timestamp'],
                'exit_date': last_row['timestamp'],
                'entry_price': entry_price,
                'exit_price': last_row['close'],
                'pnl_pct': round(pnl_pct, 2),
                'holding_days': len(df) - 1 - entry_idx,
                'type': 'OPEN'
            })
        
        return trades
    
    def compare_strategies(
        self,
        results: List[BacktestResult]
    ) -> pd.DataFrame:
        """
        Compare multiple strategy results side-by-side
        
        Args:
            results: List of BacktestResult objects
            
        Returns:
            DataFrame with comparison table
        """
        
        comparison_data = []
        
        for result in results:
            m = result.metrics
            comparison_data.append({
                'Strategy': result.strategy_name,
                'Total Return (%)': m.get('total_return_pct', 0),
                'Annualized Return (%)': m.get('annualized_return_pct', 0),
                'Volatility (%)': m.get('volatility_pct', 0),
                'Sharpe Ratio': m.get('sharpe_ratio', 0),
                'Max Drawdown (%)': m.get('max_drawdown_pct', 0),
                'Win Rate (%)': m.get('win_rate', 0),
                'P/L Ratio': m.get('profit_loss_ratio', 0),
                'Total Trades': m.get('total_trades', 0),
                'Buy & Hold (%)': m.get('buy_hold_return_pct', 0)
            })
        
        return pd.DataFrame(comparison_data)


def run_simple_backtest(
    df: pd.DataFrame,
    initial_capital: float = 100000.0,
    show_plot: bool = False
) -> Tuple[BacktestResult, Dict[str, Any]]:
    """
    Convenience function for quick backtesting
    
    Args:
        df: DataFrame with 'close' and 'signal' columns
        initial_capital: Starting capital
        show_plot: Whether to display equity curve plot
        
    Returns:
        Tuple of (BacktestResult, metrics dict)
    """
    
    bt = VectorBacktester(initial_capital=initial_capital)
    result = bt.run(df, strategy_name="QuickTest")
    
    if show_plot:
        try:
            import matplotlib.pyplot as plt
            
            fig, axes = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={'height_ratios': [3, 1]})
            
            ax1 = axes[0]
            ax1.plot(result.equity_curve['timestamp'], 
                    result.equity_curve['equity_curve'], 
                    label='Strategy', linewidth=2)
            ax1.plot(result.equity_curve['timestamp'], 
                    result.equity_curve['close'] / result.equity_curve['close'].iloc[0] * initial_capital,
                    label='Buy & Hold', linewidth=1.5, alpha=0.7)
            ax1.set_title(f'Equity Curve: {result.strategy_name}')
            ax1.set_ylabel('Portfolio Value ($)')
            ax1.legend()
            ax1.grid(True, alpha=0.3)
            
            ax2 = axes[1]
            ax2.fill_between(result.equity_curve['timestamp'], 
                           result.equity_curve['drawdown'] * 100, 
                           0, 
                           color='red', alpha=0.3, label='Drawdown')
            ax2.set_title('Drawdown')
            ax2.set_ylabel('Drawdown (%)')
            ax2.legend()
            ax2.grid(True, alpha=0.3)
            
            plt.tight_layout()
            plt.show()
            
        except ImportError:
            logger.warning("Matplotlib not available, skipping plot")
    
    return result, result.metrics


__all__ = ['VectorBacktester', 'BacktestResult', 'run_simple_backtest']
