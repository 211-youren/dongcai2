import React, { useState, useEffect } from 'react';
import { api } from '../api';

const PaperTrading = () => {
  const [account, setAccount] = useState(null);
  const [positions, setPositions] = useState([]);
  const [stockCode, setStockCode] = useState('600519');
  const [quantity, setQuantity] = useState(100);
  const [price, setPrice] = useState(1500.00);
  const [action, setAction] = useState('BUY');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');

  const fetchAccountData = async () => {
    try {
      const accRes = await api.fetchPaperAccount();
      if (accRes.status === "success") {
        setAccount(accRes.data);
      }
      const posRes = await api.fetchPaperPositions();
      if (posRes.status === "success") {
        setPositions(posRes.data.positions || []);
      }
    } catch (err) {
      setMessage(`获取数据失败: ${err.message}`);
    }
  };

  useEffect(() => {
    fetchAccountData();
    const timer = setInterval(fetchAccountData, 5000);
    return () => clearInterval(timer);
  }, []);

  const handleTrade = async (e) => {
    e.preventDefault();
    setLoading(true);
    setMessage('');
    try {
      const res = await api.placePaperOrder(stockCode, action, quantity, price);
      setMessage(`[成功] ${res.message}`);
      if (res.data && res.data.resolved_code) {
        setStockCode(res.data.resolved_code);
      }
      fetchAccountData();
    } catch (err) {
      setMessage(`[失败] ${err.message}`);
    }
    setLoading(false);
  };

  if (!account) return <div className="p-8 text-[#0bd68e] font-mono animate-pulse">Initializing Paper Trading Sandbox...</div>;

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center mb-8">
        <h2 className="text-2xl font-bold text-slate-100 flex items-center gap-3">
          <span className="w-2 h-6 bg-[#0bd68e] rounded-sm shadow-[0_0_10px_rgba(11,214,142,0.5)]"></span>
          极速模拟盘交易引擎 <span className="text-sm font-mono text-slate-500 font-normal">/ EXECUTION TERMINAL</span>
        </h2>
        <span className="text-[10px] font-mono text-[#0bd68e] bg-[#0bd68e]/10 border border-[#0bd68e]/30 px-3 py-1.5 rounded-full shadow-[0_0_15px_rgba(11,214,142,0.15)] flex items-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-[#0bd68e] animate-pulse"></span>
          LOCAL SQLITE ENGINE ACTIVE
        </span>
      </div>

      {/* Asset Overview Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
        <div className="glass-card bg-gradient-to-br from-[#151924] to-[#0B0E14] border-card-border shadow-lg p-6 relative overflow-hidden">
          <div className="text-xs text-slate-500 font-mono tracking-widest mb-2">TOTAL ASSETS</div>
          <div className="text-3xl font-black text-slate-100 font-mono tracking-tight">¥{account.total_asset.toLocaleString(undefined, {minimumFractionDigits: 2})}</div>
        </div>
        <div className="glass-card bg-gradient-to-br from-[#151924] to-[#0B0E14] border-card-border shadow-lg p-6 relative overflow-hidden">
          <div className="text-xs text-slate-500 font-mono tracking-widest mb-2">AVAILABLE CASH</div>
          <div className="text-3xl font-black text-[#8b5cf6] font-mono tracking-tight" style={{ textShadow: "0 0 15px rgba(139,92,246,0.2)" }}>¥{account.available_cash.toLocaleString(undefined, {minimumFractionDigits: 2})}</div>
        </div>
        <div className="glass-card bg-gradient-to-br from-[#151924] to-[#0B0E14] border-card-border shadow-lg p-6 relative overflow-hidden">
          <div className="text-xs text-slate-500 font-mono tracking-widest mb-2">TOTAL P&L</div>
          <div className={`text-3xl font-black font-mono tracking-tight ${account.total_pnl >= 0 ? 'text-[#f8485e]' : 'text-[#0bd68e]'}`}
               style={{ textShadow: `0 0 15px ${account.total_pnl >= 0 ? 'rgba(248,72,94,0.3)' : 'rgba(11,214,142,0.3)'}` }}>
            {account.total_pnl > 0 ? '+' : ''}¥{account.total_pnl.toLocaleString(undefined, {minimumFractionDigits: 2})}
          </div>
        </div>
        <div className="glass-card bg-gradient-to-br from-[#151924] to-[#0B0E14] border-card-border shadow-lg p-6 relative overflow-hidden">
          <div className="text-xs text-slate-500 font-mono tracking-widest mb-2">RETURN RATE</div>
          <div className={`text-3xl font-black font-mono tracking-tight ${account.total_pnl_pct >= 0 ? 'text-[#f8485e]' : 'text-[#0bd68e]'}`}
               style={{ textShadow: `0 0 15px ${account.total_pnl_pct >= 0 ? 'rgba(248,72,94,0.3)' : 'rgba(11,214,142,0.3)'}` }}>
            {account.total_pnl_pct > 0 ? '+' : ''}{account.total_pnl_pct.toFixed(2)}%
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-8">
        {/* Trading Panel */}
        <div className="md:col-span-4 glass-card bg-[#151924]/80 border-card-border p-6 shadow-2xl relative">
          <div className="absolute top-0 right-0 border-t-2 border-r-2 border-[#8b5cf6]/50 w-8 h-8 m-1 opacity-50"></div>
          <h3 className="text-sm font-bold mb-6 text-slate-300 font-mono tracking-widest uppercase border-b border-card-border pb-3">Execution Panel</h3>
          <form onSubmit={handleTrade} className="space-y-5">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-[10px] text-slate-500 mb-1.5 font-mono tracking-wider">STOCK CODE</label>
                <input 
                  type="text" 
                  value={stockCode}
                  onChange={e => setStockCode(e.target.value)}
                  className="w-full bg-[#0B0E14] border border-card-border rounded-lg p-2.5 text-slate-200 font-mono text-center focus:outline-none focus:border-[#8b5cf6] focus:shadow-[0_0_10px_rgba(139,92,246,0.2)] transition-all"
                  required
                />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500 mb-1.5 font-mono tracking-wider">DIRECTION</label>
                <select 
                  value={action}
                  onChange={e => setAction(e.target.value)}
                  className="w-full bg-[#0B0E14] border border-card-border rounded-lg p-2.5 text-slate-200 font-mono text-center focus:outline-none focus:border-[#8b5cf6] transition-all"
                >
                  <option value="BUY">买入 (BUY)</option>
                  <option value="SELL">卖出 (SELL)</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-[10px] text-slate-500 mb-1.5 font-mono tracking-wider">LIMIT PRICE</label>
                <input 
                  type="number" 
                  step="0.01"
                  value={price}
                  onChange={e => setPrice(Number(e.target.value))}
                  className="w-full bg-[#0B0E14] border border-card-border rounded-lg p-2.5 text-slate-200 font-mono text-center focus:outline-none focus:border-[#8b5cf6] focus:shadow-[0_0_10px_rgba(139,92,246,0.2)] transition-all"
                  required
                />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500 mb-1.5 font-mono tracking-wider">QUANTITY</label>
                <input 
                  type="number" 
                  step="100"
                  value={quantity}
                  onChange={e => setQuantity(Number(e.target.value))}
                  className="w-full bg-[#0B0E14] border border-card-border rounded-lg p-2.5 text-slate-200 font-mono text-center focus:outline-none focus:border-[#8b5cf6] focus:shadow-[0_0_10px_rgba(139,92,246,0.2)] transition-all"
                  required
                />
              </div>
            </div>
            <button 
              type="submit" 
              disabled={loading}
              className={`w-full py-4 mt-2 rounded-xl font-bold font-mono tracking-widest transition-all duration-300 border ${
                action === 'BUY' 
                  ? 'bg-[#f8485e]/10 border-[#f8485e]/50 text-[#f8485e] hover:bg-[#f8485e] hover:text-white hover:shadow-[0_0_20px_rgba(248,72,94,0.5)] disabled:opacity-50' 
                  : 'bg-[#0bd68e]/10 border-[#0bd68e]/50 text-[#0bd68e] hover:bg-[#0bd68e] hover:text-[#0B0E14] hover:shadow-[0_0_20px_rgba(11,214,142,0.5)] disabled:opacity-50'
              }`}
            >
              {loading ? 'EXECUTING...' : `SUBMIT ${action}`}
            </button>
            {message && (
              <div className={`p-3 rounded-lg text-xs font-mono border ${message.includes('[成功]') ? 'bg-[#0bd68e]/10 border-[#0bd68e]/30 text-[#0bd68e]' : 'bg-[#f8485e]/10 border-[#f8485e]/30 text-[#f8485e]'}`}>
                {message}
              </div>
            )}
          </form>
        </div>

        {/* Positions Table */}
        <div className="md:col-span-8 glass-card bg-[#151924]/80 border-card-border p-6 shadow-2xl relative">
          <div className="absolute top-0 right-0 border-t-2 border-r-2 border-[#0bd68e]/50 w-8 h-8 m-1 opacity-50"></div>
          <h3 className="text-sm font-bold mb-6 text-slate-300 font-mono tracking-widest uppercase border-b border-card-border pb-3">Active Positions</h3>
          {positions.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-slate-600 font-mono text-sm tracking-widest">
              [ NO ACTIVE POSITIONS FOUND ]
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-[10px] uppercase text-slate-500 font-mono border-b border-card-border">
                  <tr>
                    <th className="px-4 py-3 font-normal tracking-wider">Asset Code</th>
                    <th className="px-4 py-3 font-normal tracking-wider">Size</th>
                    <th className="px-4 py-3 font-normal tracking-wider">Avg Entry</th>
                    <th className="px-4 py-3 font-normal tracking-wider text-right">Market Val</th>
                  </tr>
                </thead>
                <tbody>
                  {positions.map((pos, idx) => (
                    <tr key={idx} className="border-b border-card-border/50 hover:bg-white/[0.02] transition-colors group">
                      <td className="px-4 py-4 font-mono font-bold text-slate-200">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#8b5cf6] inline-block mr-2 opacity-50 group-hover:opacity-100 group-hover:shadow-[0_0_8px_#8b5cf6]"></span>
                        {pos.stock_code}
                      </td>
                      <td className="px-4 py-4 font-mono text-slate-400">{pos.quantity}</td>
                      <td className="px-4 py-4 font-mono text-slate-400">¥{pos.avg_price.toFixed(2)}</td>
                      <td className="px-4 py-4 font-mono font-bold text-slate-200 text-right">¥{(pos.quantity * pos.avg_price).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default PaperTrading;
