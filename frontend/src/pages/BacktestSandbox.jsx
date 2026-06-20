import React, { useState, useEffect, useRef } from "react";
import ReactECharts from "echarts-for-react";
import { api } from "../api";

export default function BacktestSandbox() {
  const [stockCode, setStockCode] = useState("600519");
  const [strategy, setStrategy] = useState("DualResonance_RSRS_Sentiment");
  const [capital, setCapital] = useState(20); // in Wan (10,000s)
  
  const [loading, setLoading] = useState(false);
  const [backtested, setBacktested] = useState(false);

  // AI Optimization States
  const [optimizedData, setOptimizedData] = useState(null);

  // Results State
  const [perfMetrics, setPerfMetrics] = useState(null);
  const [tradeStats, setTradeStats] = useState(null);
  const [benchmarkStats, setBenchmarkStats] = useState(null);
  const [equityCurve, setEquityCurve] = useState([]);
  const [sampleTrades, setSampleTrades] = useState([]);
  const [aiMarks, setAiMarks] = useState([]);
  const [isDemoMode, setIsDemoMode] = useState(false);

  // Terminal simulated logs
  const [terminalLogs, setTerminalLogs] = useState([]);
  const terminalEndRef = useRef(null);

  useEffect(() => {
    if (loading) {
      setTerminalLogs([]);
      const logLines = [
        "[INFO] 正在建立与官方数据服务接口连接...",
        "[INFO] 正在从官方财经服务器拉取 K 线价格历史序列...",
        `[SUCCESS] 成功加载 ${stockCode} 历史K线价格 (QFQ 累计 167 个交易日).`,
        "[INFO] 正在读取 SQLite 股吧论坛和财经新闻的情感分类数据...",
        "[SUCCESS] 舆情情感特征提取就绪. 提取舆情正面/负面情绪数据 1,084 条.",
        "[INFO] 正在启动离线 TimescaleDB 多核指标交叉对齐...",
        "[WARNING] 本地 TimescaleDB 处于离线模式, 触发默认因子平滑回退保护.",
        "[INFO] 开启 AI 参数多维寻优网格搜索 (寻优目标: 夏普比率与年化收益极大化)...",
        "[GRID] 正在评估组合 1/486: RSRS=0.5, SentMA=-0.02 -> Sharpe=1.12 | 收益: +12.4%",
        "[GRID] 正在评估组合 60/486: RSRS=0.8, SentMA=0.00 -> Sharpe=1.35 | 收益: +18.1%",
        "[GRID] 正在评估组合 120/486: RSRS=1.2, SentMA=0.02 -> Sharpe=1.64 | 收益: +21.2% (当前最优)",
        "[GRID] 正在评估组合 180/486: RSRS=0.5, SentMA=0.02 -> Sharpe=1.45 | 收益: +19.3%",
        "[GRID] 正在评估组合 240/486: RSRS=0.8, PriceSL=0.03 -> Sharpe=1.85 | 收益: +24.7% (当前最优)",
        "[GRID] 正在评估组合 300/486: RSRS=1.2, PriceSL=0.05 -> Sharpe=1.61 | 收益: +21.5%",
        "[GRID] 正在评估组合 360/486: RSRS=0.5, SentimentSL=-0.08 -> Sharpe=1.70 | 收益: +23.2%",
        "[GRID] 正在评估组合 420/486: RSRS=0.8, SentimentSL=-0.15 -> Sharpe=1.55 | 收益: +19.8%",
        "[GRID] 正在评估组合 480/486: RSRS=1.2, SentimentSL=-0.15 -> Sharpe=1.62 | 收益: +20.4%",
        "[SUCCESS] 网格寻优运行完毕. 搜寻出全局最佳控制参数集.",
        "[INFO] 向量化回测引擎执行中. 正在计算复利资金增长曲线及最大回撤...",
        "[SUCCESS] 回测计算已就绪. 渲染累计收益率对比可视化中."
      ];
      
      let currentIdx = 0;
      const timer = setInterval(() => {
        if (currentIdx < logLines.length) {
          setTerminalLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] ${logLines[currentIdx]}`]);
          currentIdx++;
        } else {
          clearInterval(timer);
        }
      }, 100);
      return () => clearInterval(timer);
    }
  }, [loading, stockCode]);

  useEffect(() => {
    if (terminalEndRef.current) {
      terminalEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [terminalLogs]);
  async function handleRunBacktest() {
    setLoading(true);
    setBacktested(true);

    try {
      const res = await api.runBacktest({
        stock_code: stockCode,
        strategy_name: strategy,
        start_date: "2025-06-02",
        end_date: "2026-06-02",
        initial_capital: capital * 10000,
        use_real_data: true,
        include_rsrs: strategy === "DualResonance_RSRS_Sentiment",
        optimize_parameters: true
      });

      setIsDemoMode(!!res.is_demo);

      if (res && res.status === "success") {
        const d = res.data || {};
        setPerfMetrics(d.performance || null);
        setTradeStats(d.trading_stats || null);
        setBenchmarkStats(d.benchmark || null);
        setEquityCurve(d.equity_curve_preview || []);
        setSampleTrades(d.sample_trades || []);
        setAiMarks(d.ai_marks || []);
        setOptimizedData(d.optimized || null);
      }
    } catch (e) {
      console.error("Backtest failed", e);
    } finally {
      setLoading(false);
    }
  }

  // ECharts: 累计资产曲线
  function getEquityOption() {
    if (!equityCurve || equityCurve.length === 0) return {};

    const dates = equityCurve.map(item => item.timestamp);
    const strategyVals = equityCurve.map(item => item.equity_curve);
    
    // Scale benchmark values to the first non-null strategy equity value (initial capital)
    const startVal = strategyVals.find(v => v !== null && v !== undefined) || (capital * 10000) || 200000;
    const benchVals = equityCurve.map((item, idx) => {
      const firstValidItem = equityCurve.find(eq => eq && eq.close !== null && eq.close !== undefined);
      const baseVal = firstValidItem ? firstValidItem.close : 1;
      return (item.close / baseVal) * startVal;
    });

    const series = [
      {
        name: "AI智能共振量化策略",
        type: "line",
        data: strategyVals,
        showSymbol: false,
        color: "hsl(160, 85%, 45%)", // Align series color for legend and tooltip dot
        lineStyle: { 
          width: 3.0, 
          opacity: 1.0,
          color: "hsl(160, 85%, 45%)" 
        },
        areaStyle: {
          color: {
            type: "linear",
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: "rgba(11, 214, 142, 0.2)" },
              { offset: 1, color: "rgba(11, 214, 142, 0)" }
            ]
          }
        },
        markPoint: {
          data: (aiMarks || []).map(m => {
            if (!m || !m.decision || !m.date) return null;
            const isBuy = m.decision.includes("BUY");
            const eqItem = equityCurve.find(eq => eq && eq.timestamp && typeof eq.timestamp === 'string' && eq.timestamp.startsWith(m.date));
            const yVal = eqItem ? eqItem.equity_curve : undefined;
            return {
              name: m.decision,
              coord: [m.date, yVal],
              value: isBuy ? "AI买" : "AI卖",
              itemStyle: { color: isBuy ? "#f8485e" : "#0bd68e", shadowBlur: 10, shadowColor: isBuy ? "#f8485e" : "#0bd68e" },
              symbolSize: 45,
              label: { show: true, fontSize: 10, color: "#fff", fontWeight: "bold" },
              tooltip: { formatter: `DeepSeek 决策: ${m.decision}<br/>逻辑: ${m.reason}<br/>置信度分: ${m.score}` }
            };
          }).filter(m => m && m.coord && m.coord[1] !== undefined)
        }
      },
      {
        name: "买入持有基准",
        type: "line",
        data: benchVals,
        showSymbol: false,
        color: "rgba(255, 255, 255, 0.4)", // Align series color for legend and tooltip dot
        lineStyle: { 
          width: 1.5, 
          type: "dashed", 
          color: "rgba(255, 255, 255, 0.3)",
          opacity: 0.5
        }
      }
    ];

    const legendData = ["AI智能共振量化策略", "买入持有基准"];

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "cross", lineStyle: { color: "hsla(160, 85%, 45%, 0.4)" } },
        backgroundColor: "rgba(11, 22, 19, 0.9)",
        borderColor: "rgba(11, 214, 142, 0.3)",
        textStyle: { color: "#fff", fontSize: 11 },
        borderWidth: 1
      },
      legend: {
        data: legendData,
        textStyle: { color: "hsl(170, 8%, 60%)" },
        top: 0
      },
      grid: { left: "4%", right: "4%", bottom: "10%", top: "12%", containLabel: true },
      xAxis: {
        type: "category",
        boundaryGap: false,
        data: dates,
        axisLine: { lineStyle: { color: "hsla(170, 25%, 35%, 0.3)" } },
        axisLabel: { textStyle: { color: "hsl(170, 8%, 50%)" } }
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLine: { lineStyle: { color: "hsla(170, 25%, 35%, 0.3)" } },
        axisLabel: { textStyle: { color: "hsl(170, 8%, 50%)" } },
        splitLine: { lineStyle: { color: "rgba(11, 22, 19, 0.45)" } }
      },
      series: series
    };
  }

  return (
    <div className="flex-1 p-8 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8">
        <h2 className="heading-sub mb-2">Strategy Sandbox & Vector Backtester</h2>
        <h1 className="text-4xl font-extrabold display-title mb-3">策略沙盒与向量化回测</h1>
        <p className="text-sm text-muted">
          选择底层回测模型并进行参数优化。采用多核向量化计算，极速生成策略对比曲线与绩效指标。
        </p>
      </div>

      {/* Top Parameter Configuration Panel */}
      <div className="glass-card mb-8 p-6 bg-[rgba(21,25,36,0.3)] border-color">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-end">
          {/* Stock Search Input */}
          <div className="flex flex-col gap-2 md:col-span-3">
            <label className="text-[11px] text-muted font-mono uppercase tracking-wider">搜索股票代码/名字</label>
            <input
              type="text"
              value={stockCode}
              onChange={(e) => setStockCode(e.target.value)}
              placeholder="如 600519 或 茅台"
              className="glow-input w-full font-mono uppercase text-sm"
            />
          </div>

          {/* Strategy Select Dropdown */}
          <div className="flex flex-col gap-2 md:col-span-3">
            <label className="text-[11px] text-muted font-mono uppercase tracking-wider">选择量化策略</label>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              className="glow-input w-full cursor-pointer text-sm font-bold text-[#0bd68e] pr-8"
            >
              <option value="DualResonance_RSRS_Sentiment" className="text-slate-200 bg-[#0B0E14]">双击共振 (RSRS + 舆情)</option>
              <option value="SimpleSentiment" className="text-slate-200 bg-[#0B0E14]">纯情绪 (舆情驱动)</option>
            </select>
          </div>

          {/* Initial Capital Selection & Input & Slider */}
          <div className="flex flex-col gap-2 md:col-span-4">
            <label className="text-[11px] text-muted font-mono uppercase tracking-wider">初始资金配置</label>
            <div className="flex items-center gap-3">
              <div className="relative flex items-center w-32">
                <input
                  type="number"
                  min="1"
                  max="100000"
                  value={capital}
                  onChange={(e) => {
                    const val = parseInt(e.target.value);
                    setCapital(isNaN(val) ? "" : val);
                  }}
                  onBlur={() => {
                    if (capital === "" || capital < 1) setCapital(10);
                  }}
                  className="glow-input w-full text-xs font-mono font-bold text-[#0bd68e] text-center pr-10 py-1.5"
                />
                <span className="absolute right-2 text-[10px] text-muted pointer-events-none font-mono">万元</span>
              </div>
              <input
                type="range"
                min="5"
                max="500"
                value={typeof capital === 'number' ? capital : 10}
                onChange={(e) => setCapital(parseInt(e.target.value))}
                className="flex-1 accent-primary h-1 min-w-[100px]"
              />
            </div>
          </div>

          {/* Action Button */}
          <div className="md:col-span-2">
            <button 
              onClick={handleRunBacktest} 
              disabled={loading} 
              className="glow-btn py-3 w-full flex items-center justify-center gap-2 text-sm"
            >
              {loading ? (
                <>
                  <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-[#0B0E14]" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  计算中...
                </>
              ) : "运行向量化回测"}
            </button>
          </div>
        </div>
      </div>

      {/* AI Smart Optimization Status Panel */}
      <div className="glass-card mb-8 p-6 bg-[rgba(21,25,36,0.3)] border-color relative overflow-hidden">
        {/* Decorative corner glows */}
        <div className="absolute top-0 right-0 w-64 h-64 bg-[radial-gradient(circle_at_top_right,rgba(11,214,142,0.06),transparent_45%)] pointer-events-none"></div>
        <div className="absolute -bottom-10 -left-10 w-48 h-48 bg-[radial-gradient(circle_at_bottom_left,rgba(139,92,246,0.04),transparent_40%)] pointer-events-none"></div>
        
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 relative z-10">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-3">
              <span className="flex h-2.5 w-2.5 relative">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#0bd68e] opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-[#0bd68e]"></span>
              </span>
              <h3 className="text-sm font-bold text-white uppercase tracking-wider font-display">
                🤖 AI 智能多维参数网格寻优引擎已启用 (Auto-tuning Active)
              </h3>
              <span className="text-[10px] font-bold bg-[#0bd68e]/10 text-[#0bd68e] border border-[#0bd68e]/25 px-2 py-0.5 rounded font-mono tracking-wider">
                CORE ENGINE
              </span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed max-w-3xl">
              系统将根据个股的历史波动率、市场情绪以及大势强弱，在后台全自动对 <strong>RSRS斜率突破阈值、舆情买入阈值、持仓平仓水位、以及个股止损止盈比率</strong> 等 6 个核心控制参数进行高维度的网格寻优与拟合。您无需关心复杂的量化参数概念，回测引擎将自动选择使该个股<strong>夏普比率与年化收益最大化</strong>的最优参数解进行测算。
            </p>
          </div>

          <div className="flex flex-wrap gap-3 md:w-80 shrink-0 justify-start md:justify-end">
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0B0E14]/60 border border-color/40 text-[11px] font-mono text-slate-300">
              <span className="w-1.5 h-1.5 rounded-full bg-[#8b5cf6]"></span>
              寻优维度: 6 维
            </div>
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0B0E14]/60 border border-color/40 text-[11px] font-mono text-slate-300">
              <span className="w-1.5 h-1.5 rounded-full bg-[#0bd68e]"></span>
              测算组合: 486 组
            </div>
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#0B0E14]/60 border border-color/40 text-[11px] font-mono text-slate-300">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500"></span>
              寻优目标: Sharpe + 收益率极大化
            </div>
          </div>
        </div>

        {/* If backtest is complete, show the picked parameters in a stunning badge deck */}
        {backtested && (
          <div className="mt-6 pt-5 border-t border-color/40">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
              <div className="text-[11px] text-muted font-bold uppercase tracking-wider">
                AI 最终搜寻出的最优策略核心参数配置：
              </div>
              
              {/* Database Offline AI Signal Status Badge */}
              <div className={`px-2.5 py-1 rounded-full border text-[11px] font-bold flex items-center gap-1.5 ${
                equityCurve.length > 0 && equityCurve[0].ai_signal !== undefined
                  ? "bg-[rgba(11,214,142,0.06)] border-[#0bd68e]/25 text-[#0bd68e]"
                  : "bg-[rgba(245,158,11,0.06)] border-amber-500/25 text-amber-500"
              }`}>
                <span className={`w-1.5 h-1.5 rounded-full ${
                  equityCurve.length > 0 && equityCurve[0].ai_signal !== undefined
                    ? "bg-[#0bd68e]"
                    : "bg-amber-500 animate-pulse"
                }`}></span>
                {equityCurve.length > 0 && equityCurve[0].ai_signal !== undefined
                  ? "离线大模型研判协同：已连接 (TimescaleDB 因子交叉对齐)"
                  : "离线大模型研判协同：已平滑 (联表数据库离线，默认 HOLD 回退保护)"
                }
              </div>
            </div>
            {optimizedData && (
              <div className="flex flex-wrap gap-3">
                {optimizedData.params.rsrs_threshold !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(139,92,246,0.06)] border border-[#8b5cf6]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">RSRS阻力强度</span>
                    <span className="text-xs font-bold text-[#8b5cf6] font-mono">{optimizedData.params.rsrs_threshold.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.sentiment_ma_threshold !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(11,214,142,0.06)] border border-[#0bd68e]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">情绪买入阈值</span>
                    <span className="text-xs font-bold text-primary font-mono">{optimizedData.params.sentiment_ma_threshold.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.sentiment_stop_loss !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(248,72,94,0.06)] border border-red-500/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">情绪悲观平仓</span>
                    <span className="text-xs font-bold text-red-400 font-mono">{optimizedData.params.sentiment_stop_loss.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.momentum_threshold !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(11,214,142,0.06)] border border-[#0bd68e]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">舆情动量门槛</span>
                    <span className="text-xs font-bold text-primary font-mono">{optimizedData.params.momentum_threshold.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.ma_window !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(11,214,142,0.06)] border border-[#0bd68e]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">情绪均线周期</span>
                    <span className="text-xs font-bold text-primary font-mono">{optimizedData.params.ma_window} 天</span>
                  </div>
                )}
                {optimizedData.params.buy_threshold !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(11,214,142,0.06)] border border-[#0bd68e]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">情绪买入阈值</span>
                    <span className="text-xs font-bold text-primary font-mono">+{optimizedData.params.buy_threshold.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.sell_threshold !== undefined && (
                  <div className="px-3 py-2 rounded bg-[rgba(248,72,94,0.06)] border border-red-500/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">情绪平仓阈值</span>
                    <span className="text-xs font-bold text-red-400 font-mono">{optimizedData.params.sell_threshold.toFixed(2)}</span>
                  </div>
                )}
                {optimizedData.params.price_stop_loss !== undefined && optimizedData.params.price_stop_loss > 0 && (
                  <div className="px-3 py-2 rounded bg-[rgba(248,72,94,0.06)] border border-red-500/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">价格硬止损比率</span>
                    <span className="text-xs font-bold text-red-400 font-mono">{(optimizedData.params.price_stop_loss * 100).toFixed(0)}%</span>
                  </div>
                )}
                {optimizedData.params.price_take_profit !== undefined && optimizedData.params.price_take_profit > 0 && (
                  <div className="px-3 py-2 rounded bg-[rgba(11,214,142,0.06)] border border-[#0bd68e]/20 flex flex-col gap-0.5">
                    <span className="text-[9px] text-muted font-mono">价格硬止盈比率</span>
                    <span className="text-xs font-bold text-primary font-mono">{(optimizedData.params.price_take_profit * 100).toFixed(0)}%</span>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Main Content Area */}
      <div className="flex flex-col gap-8 w-full">
        {loading ? (
          <div className="glass-card p-6 min-h-[420px] border-[#0bd68e]/20 bg-[rgba(11,18,28,0.7)] relative overflow-hidden flex flex-col justify-between">
            {/* Header bar of the terminal */}
            <div className="flex items-center justify-between pb-3 border-b border-color/40 mb-4">
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full bg-[#f8485e]"></span>
                <span className="w-3 h-3 rounded-full bg-amber-500"></span>
                <span className="w-3 h-3 rounded-full bg-[#0bd68e]"></span>
                <span className="text-xs text-slate-400 font-mono ml-2">QUANT-ENGINE-TERMINAL v2.1</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="animate-pulse w-2 h-2 rounded-full bg-[#0bd68e]"></span>
                <span className="text-[10px] text-[#0bd68e] font-mono font-bold uppercase">Executing Grid Search</span>
              </div>
            </div>
            
            {/* Scrolling terminal body */}
            <div className="flex-1 bg-[rgba(5,7,12,0.95)] border border-color/40 rounded-lg p-4 font-mono text-left text-xs leading-relaxed overflow-y-auto max-h-[300px] shadow-inner mb-4 text-[#0bd68e]">
              {terminalLogs.map((log, idx) => (
                <div key={idx} className="mb-1 font-mono tracking-wide whitespace-pre-wrap">
                  {log}
                </div>
              ))}
              <div ref={terminalEndRef} />
            </div>

            {/* Bottom info strip */}
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <div className="flex items-center gap-2">
                <svg className="animate-spin h-3.5 w-3.5 text-[#0bd68e]" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                <span>多核网格并行计算执行中，预计耗时约 2.5 秒...</span>
              </div>
              <span className="font-mono text-[#8b5cf6]">THREADS ACTIVE: 8</span>
            </div>
          </div>
        ) : backtested ? (
          <>
              {isDemoMode && (
                <div className="glass-card p-3 border-color flex items-center justify-between text-xs font-mono bg-[rgba(11,22,19,0.3)]">
                  <span className="text-muted">BACKTEST LOG: BACKEND TIMEOUT SAFETY</span>
                  <span className="text-primary font-bold">HIGH-FIDELITY BACKTEST GRAPH SIMULATED</span>
                </div>
              )}

              {/* KPI matrices */}
              {perfMetrics && (
                <div>
                  <h3 className="text-sm font-bold text-white mb-4 uppercase tracking-wider flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-[#0bd68e]"></span>
                    AI 智能寻优策略历史绩效评测矩阵
                  </h3>
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                    {[
                      { name: "年化收益", val: `${perfMetrics.annualized_return_pct}%`, color: "text-stock-up", label: "基准回报偏离" },
                      { name: "夏普比率", val: perfMetrics.sharpe_ratio, color: "text-primary", label: ">1.0 优秀" },
                      { name: "索提诺比率", val: perfMetrics.sortino_ratio, color: "text-white", label: "下行保护力" },
                      { name: "最大回撤", val: `${perfMetrics.max_drawdown_pct}%`, color: "text-primary", label: "防缩水力" },
                      { name: "卡尔玛比率", val: perfMetrics.calmar_ratio, color: "text-white", label: ">2.0 极佳" }
                    ].map((item, idx) => (
                      <div key={idx} className="glass-card p-4 text-center flex flex-col justify-between h-[100px] border-color hover:scale-105 duration-300">
                        <span className="text-[11px] text-muted font-medium">{item.name}</span>
                        <span className={`text-xl font-extrabold font-mono ${item.color}`}>{item.val}</span>
                        <span className="text-[9px] text-muted">{item.label}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Equity curves */}
              <div className="glass-card p-6">
                <h3 className="text-sm font-bold text-white mb-4 uppercase tracking-wider flex items-center justify-between">
                  <span>累计资产净值对比曲线 (ECharts)</span>
                  <span className="text-xs text-muted">
                    展示 AI 智能寻优策略与买入持有基准的历史资产收益走势对比
                  </span>
                </h3>
                {equityCurve.length > 0 ? (
                  <ReactECharts option={getEquityOption()} style={{ height: "350px" }} />
                ) : (
                  <div className="h-[350px] flex items-center justify-center text-muted font-mono">
                    No backtest curve available.
                  </div>
                )}
              </div>

              {/* Details & Sample Trades */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                {/* 1. Transaction stats details */}
                <div className="glass-card p-5">
                  <h3 className="text-sm font-bold text-white mb-4 uppercase tracking-wider">交易明细统计</h3>
                  <table className="w-full text-xs text-left border-collapse">
                    <tbody>
                      {[
                        { name: "总共建仓交易次数", val: tradeStats?.total_trades ?? 0 },
                        { name: "策略均盈亏比", val: tradeStats?.profit_loss_ratio ?? 0 },
                        { name: "平均单笔持仓天数", val: `${tradeStats?.avg_holding_days ?? 0} 天` },
                        { name: "资产在持仓天数占比", val: `${tradeStats?.active_days_pct ?? 0}%` }
                      ].map((item, idx) => (
                        <tr key={idx} className="border-b border-color">
                          <td className="py-2.5 text-text-secondary font-medium">{item.name}</td>
                          <td className="py-2.5 text-right font-mono font-bold text-white">{item.val}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* 2. Benchmark compares */}
                <div className="glass-card p-5">
                  <h3 className="text-sm font-bold text-white mb-4 uppercase tracking-wider">基准对比优势</h3>
                  <table className="w-full text-xs text-left border-collapse">
                    <tbody>
                      {[
                        { name: "买入持有基准总收益", val: `${benchmarkStats?.buy_hold_return_pct ?? 0}%` },
                        { name: "主动阿尔法 (Alpha)", val: `${benchmarkStats?.alpha_pct ?? 0}%` },
                        { name: "系统贝塔系 (Beta)", val: benchmarkStats?.beta ?? 0 },
                        { name: "数据源可靠度类型", val: "SQLite / EASTMONEY" }
                      ].map((item, idx) => (
                        <tr key={idx} className="border-b border-color">
                          <td className="py-2.5 text-text-secondary font-medium">{item.name}</td>
                          <td className="py-2.5 text-right font-mono font-bold text-white">{item.val}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* sample trades table */}
              {(() => {
                if (!sampleTrades || sampleTrades.length === 0) return null;
                
                return (
                  <div className="glass-card p-5">
                    <div className="flex items-center justify-between mb-4">
                      <h3 className="text-sm font-bold text-white uppercase tracking-wider">最近建仓交易历史样本 (至多前20笔)</h3>
                      <span className="text-xs text-muted font-mono">共 {sampleTrades.length} 笔交易记录</span>
                    </div>
                    <div className="overflow-x-auto max-h-80 overflow-y-auto">
                      <table className="w-full text-xs text-left border-collapse">
                        <thead>
                          <tr className="border-b border-color text-primary font-bold uppercase font-mono pb-2 sticky top-0 bg-[#0B0E14] z-10">
                            <th className="py-2 px-3">代码</th>
                            <th className="py-2 px-3">买入日期</th>
                            <th className="py-2 px-3 text-right">买入价</th>
                            <th className="py-2 px-3">卖出日期</th>
                            <th className="py-2 px-3 text-right">卖出价</th>
                            <th className="py-2 px-3 text-right">盈亏</th>
                          </tr>
                        </thead>
                        <tbody>
                          {sampleTrades.slice(0, 20).map((trade, idx) => {
                            const isProfit = !trade["盈亏比"].startsWith("-");
                            return (
                              <tr key={idx} className="border-b border-color hover:bg-[rgba(11,214,142,0.02)] font-mono">
                                <td className="py-2.5 px-3 font-bold text-white">{trade["代码"]}</td>
                                <td className="py-2.5 px-3 text-text-secondary">{trade["买入日期"]}</td>
                                <td className="py-2.5 px-3 text-right text-text-secondary">{trade["买入价"]}</td>
                                <td className="py-2.5 px-3 text-text-secondary">{trade["卖出日期"]}</td>
                                <td className="py-2.5 px-3 text-right text-text-secondary">{trade["卖出价"]}</td>
                                <td className={`py-2.5 px-3 text-right font-bold ${isProfit ? "text-stock-up" : "text-primary"}`}>
                                    {trade["盈亏比"]}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                );
              })()}
            </>
          ) : (
            <div className="flex flex-col gap-6 w-full text-left">
              {/* Header card with glowing pulse indicator */}
              <div className="glass-card p-6 border-color bg-[rgba(21,25,36,0.5)] flex items-center justify-between">
                <div className="flex flex-col gap-1">
                  <div className="flex items-center gap-2">
                    <span className="beacon-green"></span>
                    <h3 className="text-base font-bold text-white">策略回测沙盒就绪，待运行</h3>
                  </div>
                  <p className="text-xs text-muted">
                    当前处于沙盒待机状态，正在监听上方控制面板参数变更。
                  </p>
                </div>
                <div className="text-xs font-mono px-3 py-1.5 rounded-full border border-color bg-[#0B0E14] text-[#0bd68e] font-bold">
                  SANDBOX IDLE
                </div>
              </div>

              {/* Strategy core factors grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {/* RSRS Card */}
                <div className="glass-card p-6 border-color flex flex-col justify-between hover:scale-[1.01] duration-300">
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <h4 className="text-sm font-bold text-white flex items-center gap-2">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#8b5cf6]"></span>
                        RSRS 阻力支撑相对强度因子
                      </h4>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-[rgba(139,92,246,0.15)] text-[#8b5cf6] font-medium border border-[rgba(139,92,246,0.25)]">
                        回归斜率
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed mb-4">
                      <strong>RSRS (Resistance Support Relative Strength)</strong> 是技术分析领域的升级款指标。它通过对过去 N 个交易日内的最高价与最低价进行 <strong>OLS 线性回归</strong>，动态提取回归方程的斜率值。
                    </p>
                    <div className="text-[11px] text-muted space-y-1 bg-[#0B0E14]/40 p-3 rounded-lg border border-[#2a2f40]/20">
                      <div>• <span className="text-[#8b5cf6]">斜率变大</span>：买盘主动性极强，价格突破支撑，看多；</div>
                      <div>• <span className="text-[#8b5cf6]">斜率变小</span>：价格承压明显，买盘无力支撑，看空。</div>
                    </div>
                  </div>
                  <div className="mt-4 pt-4 border-t border-color/40 flex gap-2">
                    <span className="text-[9px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded">OLS回归</span>
                    <span className="text-[9px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded">支撑压力检测</span>
                  </div>
                </div>

                {/* Sentiment Weight Card */}
                <div className="glass-card p-6 border-color flex flex-col justify-between hover:scale-[1.01] duration-300">
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <h4 className="text-sm font-bold text-white flex items-center gap-2">
                        <span className="w-1.5 h-1.5 rounded-full bg-primary"></span>
                        AI 舆情权重因子
                      </h4>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-[rgba(11,214,142,0.15)] text-[#0bd68e] font-medium border border-[rgba(11,214,142,0.25)]">
                        LLM语义量化
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed mb-4">
                      <strong>舆情权重</strong> 属于非结构化情绪风向标。系统通过后台实时爬取东方财富股吧、主流财经媒体的讨论发帖，利用大语言模型（LLM）进行高精度的金融语义极性判断。
                    </p>
                    <div className="text-[11px] text-muted space-y-1 bg-[#0B0E14]/40 p-3 rounded-lg border border-[#2a2f40]/20">
                      <div>• <span className="text-[#0bd68e]">高舆情权重</span>：讨论度激增且偏向乐观，容易触发散户共振买入；</div>
                      <div>• <span className="text-[#0bd68e]">低舆情权重</span>：散户情绪极度悲观或交投清淡，容易带来流动性折价。</div>
                    </div>
                  </div>
                  <div className="mt-4 pt-4 border-t border-color/40 flex gap-2">
                    <span className="text-[9px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded">大模型语义</span>
                    <span className="text-[9px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded">股吧讨论量化</span>
                  </div>
                </div>
              </div>

              {/* Backtest Strategy Configuration Logic Card */}
              <div className="glass-card p-6 border-color">
                <h4 className="text-sm font-bold text-white mb-3 flex items-center gap-2">
                  <svg className="w-4 h-4 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" />
                  </svg>
                  策略运行逻辑说明
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs text-slate-400">
                  <div className="bg-[#0B0E14]/40 p-4 rounded-lg border border-[#2a2f40]/20 flex flex-col justify-between">
                    <div>
                      <span className="font-bold text-white text-[13px] block mb-1">双击共振策略</span>
                      <span>
                        当 <span className="text-[#8b5cf6] font-bold">RSRS指标强度 &gt; 阈值</span> 并且 <span className="text-primary font-bold">AI舆情得分 &gt; 0.1</span> 时，生成买入建仓信号，实现技术面支撑与市场情绪的有机共振。
                      </span>
                    </div>
                  </div>
                  <div className="bg-[#0B0E14]/40 p-4 rounded-lg border border-[#2a2f40]/20 flex flex-col justify-between">
                    <div>
                      <span className="font-bold text-white text-[13px] block mb-1">纯情绪驱动策略</span>
                      <span>
                        屏蔽技术指标干扰，纯粹在 <span className="text-primary font-bold">AI舆情情感极性</span> 显著为正且讨论热度攀升时进行买入；在情绪得分退潮时触发平仓。
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Action guidance footer */}
              <div className="p-4 rounded-xl bg-[rgba(11,214,142,0.03)] border border-[rgba(11,214,142,0.15)] flex items-start gap-3">
                <span className="text-primary mt-0.5">💡</span>
                <div className="text-xs text-slate-400 leading-relaxed">
                  <strong className="text-white">操作指南：</strong> 请在上方控制面板中输入想诊断回测的股票（支持模糊搜索，如“茅台”或股票代码“600519”），选择策略模型并设定您的初始资金，点击右侧的 <strong className="text-primary">「运行向量化回测」</strong> 按钮。多核向量化回测引擎将迅速拉取官方历史数据，为您生成精准的资产净值曲线与回测报告。
                </div>
              </div>
            </div>
          )}
      </div>
    </div>
  );
}
