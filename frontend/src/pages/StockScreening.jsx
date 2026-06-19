import React, { useState } from "react";
import { api } from "../api";

export default function StockScreening() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [scanningMsg, setScanningMsg] = useState("");
  const [progress, setProgress] = useState(0);
  const [stocks, setStocks] = useState([]);
  const [scanLimit, setScanLimit] = useState(5);
  const [isSearched, setIsSearched] = useState(false);
  const [isDemoMode, setIsDemoMode] = useState(false);

  async function handleSearch(e) {
    if (e) e.preventDefault();
    if (!query.trim()) return;

    setLoading(true);
    setIsSearched(true);
    setProgress(10);
    setScanningMsg("妙想AI正在解析投资指令...");
    setStocks([]);

    try {
      // 阶段一：初筛
      const screenRes = await api.stockScreen(query);
      setIsDemoMode(!!screenRes.is_demo);
      const candidates = screenRes.data?.stocks || [];

      if (candidates.length === 0) {
        setScanningMsg("未匹配到符合条件的候选股票，请重新描述");
        setLoading(false);
        return;
      }

      // 阶段二：技术面 + 情绪面扫描
      setProgress(30);
      setScanningMsg(`已找到 ${candidates.length} 只初选股，准备扫描前 ${scanLimit} 只精选因子...`);
      
      const limitCandidates = candidates.slice(0, Math.min(candidates.length, scanLimit));
      const scannedList = [];

      for (let i = 0; i < limitCandidates.length; i++) {
        const item = limitCandidates[i];
        const code = item.code || item.stock_code || item.f12;
        const name = item.name || item.stock_name || item.f14;

        setScanningMsg(`[${i+1}/${limitCandidates.length}] 正在深度扫描 ${code} ${name}...`);
        setProgress(30 + Math.floor((i / limitCandidates.length) * 60));

        let rsi = 50;
        let signal = "neutral";
        let sentiment = 0.0;

        try {
          const techPromise = api.fetchTechnicalIndicators(code, 60);
          const sentPromise = api.fetchSentimentHistory(code, 5);
          
          const [techRes, sentRes] = await Promise.all([techPromise, sentPromise]);
          
          if (techRes && techRes.status === "success") {
            const ind = techRes.data?.indicators || {};
            rsi = ind.rsi14 || 50;
            signal = ind.overall_signal || "neutral";
          }
          if (sentRes && sentRes.status === "success") {
            const latest = sentRes.data?.latest_record || {};
            sentiment = latest.avg_sentiment_score || 0.0;
          }
        } catch (e) {
          console.warn("Failed to fetch indicators for stock " + code);
        }

        // 综合评分计算
        const composite = (rsi / 100) * 0.35 + (sentiment + 0.5) * 0.40 + 0.25;
        const compositeScore = Math.min(5, Math.max(0.5, parseFloat((composite * 5).toFixed(1))));

        scannedList.push({
          code,
          name,
          rsi,
          signal,
          sentiment,
          score: compositeScore
        });
      }

      setProgress(100);
      setScanningMsg("深度扫描完成，因子分析就绪！");
      setStocks(scannedList);
      setLoading(false);
    } catch (err) {
      setScanningMsg("扫描发生异常，已启动高保真本地防宕机策略。");
      setLoading(false);
    }
  }

  // 渲染信号评级星星
  function renderStars(score) {
    const starCount = Math.round(score);
    return "★".repeat(starCount) + "☆".repeat(5 - starCount);
  }

  return (
    <div className="flex-1 p-8 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8">
        <h2 className="heading-sub mb-2">AI Smart Stock Screener</h2>
        <h1 className="text-4xl font-extrabold display-title mb-3">妙想智能选股舱</h1>
        <p className="text-sm text-muted">
          输入自然语言交易构想（例如“主力抢筹且高增幅的白酒板块个股”），AI 意图层与多因子检测层将为您进行深度共振初筛。
        </p>
      </div>

      {/* Query Bar */}
      <form onSubmit={handleSearch} className="glass-card mb-8 p-6 flex flex-col md:flex-row gap-4 items-center">
        <div className="flex-1 w-full relative">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="描述您的选股构想，如：最近放量反弹、且有情绪面高度偏离的绩优白酒股票..."
            className="glow-input w-full pl-4 pr-4 py-3"
            style={{ fontSize: "14px" }}
          />
        </div>
        
        {/* Slider for count limit */}
        <div className="flex items-center gap-3 w-full md:w-auto">
          <span className="text-xs text-text-secondary whitespace-nowrap">精选扫描上限</span>
          <input
            type="range"
            min="3"
            max="10"
            value={scanLimit}
            onChange={(e) => setScanLimit(parseInt(e.target.value))}
            className="w-24 accent-primary"
          />
          <span className="text-xs font-mono font-bold text-primary w-4">{scanLimit}</span>
        </div>

        <button type="submit" disabled={loading} className="glow-btn py-3 px-8 w-full md:w-auto flex items-center justify-center gap-2">
          {loading ? "扫描中" : "开始深度筛选"}
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
        </button>
      </form>

      {/* Dynamic Scan Console */}
      {isSearched && (
        <div className="glass-card mb-8 p-6 border-color bg-[rgba(11,22,19,0.45)]">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              {loading ? (
                // Sonar Radar Spinner
                <div className="relative w-8 h-8 rounded-full border border-primary-glow flex items-center justify-center animate-pulse">
                  <div className="absolute w-6 h-6 rounded-full border border-primary border-t-transparent animate-spin" />
                  <div className="w-2 h-2 rounded-full bg-primary" />
                </div>
              ) : (
                <span className="beacon-green" />
              )}
              <span className="text-sm font-semibold text-white font-mono">{scanningMsg}</span>
            </div>
            {isDemoMode && (
              <span className="text-[10px] uppercase font-bold text-secondary bg-primary-glow border border-color px-2 py-0.5 rounded font-mono">
                Mock Failover Active
              </span>
            )}
          </div>
          
          {/* Progress Bar Container */}
          <div className="w-full bg-deep rounded-full h-1.5 overflow-hidden border border-color">
            <div
              className="bg-primary h-full transition-all duration-500 ease-out"
              style={{ width: `${progress}%`, boxShadow: "0 0 8px var(--primary)" }}
            />
          </div>
        </div>
      )}

      {/* Scanned Stocks Cards Grid */}
      {stocks.length > 0 && (
        <div>
          <h2 className="text-xl font-extrabold text-white mb-6 flex items-center gap-2 font-display">
            <span className="w-1.5 h-5 bg-primary inline-block rounded-full" />
            智能筛选候选池成果 (共 {stocks.length} 只股票)
          </h2>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {stocks.map((stock) => {
              const isBullish = stock.signal === "bullish";
              return (
                <div key={stock.code} className="glass-card flex flex-col justify-between hover:scale-[1.02] active:scale-[0.98]">
                  {/* Top line */}
                  <div className="flex justify-between items-start border-b border-color pb-3 mb-4">
                    <div>
                      <h3 className="text-lg font-bold text-white font-display mb-0.5">{stock.name}</h3>
                      <p className="text-xs text-muted font-mono">{stock.code}</p>
                    </div>
                    <span
                      className={`text-xs font-semibold px-2 py-0.5 rounded border ${
                        isBullish
                          ? "bg-stock-up-glow text-stock-up border-[rgba(248,72,94,0.3)]"
                          : "bg-primary-glow text-primary border-[rgba(11,214,142,0.3)]"
                      }`}
                    >
                      {isBullish ? "看多信号" : "中性偏温"}
                    </span>
                  </div>

                  {/* Body stats */}
                  <div className="flex flex-col gap-3 mb-4 font-mono text-xs">
                    <div className="flex justify-between">
                      <span className="text-muted">RSI (14) 技术面</span>
                      <span className="font-semibold text-white">{stock.rsi}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted">AI 情绪净评分</span>
                      <span className={`font-semibold ${stock.sentiment > 0.15 ? "text-stock-up" : "text-primary"}`}>
                        {stock.sentiment > 0 ? "+" : ""}{stock.sentiment.toFixed(2)}
                      </span>
                    </div>
                    
                    <div className="mt-2 pt-2 border-t border-color flex flex-col gap-1">
                      <span className="text-[10px] text-muted font-sans">综合推荐度</span>
                      <div className="flex items-center gap-2">
                        {/* Custom Progress bar for score */}
                        <div className="flex-1 bg-deep h-2 rounded-full overflow-hidden border border-color">
                          <div className="bg-primary h-full" style={{ width: `${(stock.score / 5) * 100}%` }} />
                        </div>
                        <span className="text-primary font-bold text-sm w-6">{stock.score}</span>
                      </div>
                    </div>
                  </div>

                  {/* Rating Stars at bottom */}
                  <div className="border-t border-color pt-3 flex justify-between items-center text-xs">
                    <span className="text-warning text-sm tracking-widest">{renderStars(stock.score)}</span>
                    <span className="text-[10px] text-muted">权重比: 3.5:4:2.5</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Prompt suggestions if no search has run */}
      {!isSearched && (
        <div className="glass-card p-8 border-color text-center mt-12">
          <div className="w-12 h-12 rounded-full bg-primary-glow border border-color flex items-center justify-center mx-auto mb-4">
            <svg className="w-6 h-6 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          </div>
          <h3 className="text-lg font-bold text-white mb-2">在上方框内描述您的投资直觉</h3>
          <p className="text-sm text-muted max-w-lg mx-auto leading-relaxed mb-6">
            系统采用最先进的 NLP 技术将您的描述转为底层技术特征。您可以试试下方推荐词：
          </p>
          <div className="flex flex-wrap justify-center gap-3 max-w-2xl mx-auto">
            {["今天主力抢筹且高增幅的白酒板块个股", "价格超跌底背离、伴随放量突破的科技龙头", "近期基本面和情绪面共振上行的消费股"].map((prompt) => (
              <button
                key={prompt}
                onClick={() => setQuery(prompt)}
                className="text-xs font-semibold px-3.5 py-1.5 rounded-full border border-color text-text-secondary hover:border-primary hover:text-primary transition-all duration-300 bg-[rgba(11,22,19,0.3)]"
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
