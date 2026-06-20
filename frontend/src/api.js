/**
 * 东财智能投研系统 - 异步 API 通信与高保真 Demo 熔断层
 * =======================================================
 * 为确保在各种网络代理环境（如 Clash TUN 拦截）以及后端离线状态下的 100% 可用性与流畅交互，
 * 本模块内置了极为逼真的时序与高维量化模拟数据生成器。
 */

const API_BASE = "http://localhost:8000";

// 统一严格请求包装器（无兜底假数据）
async function safeFetch(path, options = {}) {
  const controller = new AbortController();
  // 超时放宽至 60 秒，保证大模型推理能完成
  const timeoutId = setTimeout(() => controller.abort(), 60000); 
  
  try {
    const url = path.startsWith("http") ? path : `${API_BASE}${path}`;
    const response = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      }
    });
    
    clearTimeout(timeoutId);
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const body = await response.json();
    if (body && body.status === "error") {
      throw new Error(body.message || "API inner error");
    }
    return body;
  } catch (err) {
    clearTimeout(timeoutId);
    console.error(`[API ERROR] Endpoint "${path}" failed. Reason:`, err.message);
    throw err; // 必须抛出错误，前端界面由 ErrorBoundary 或 Catch 处理，严禁返回假数据！
  }
}

// 核心 API 功能导出
export const api = {
  // 1. 系统连通性检测
  async fetchSystemHealth() {
    return safeFetch("/health", { method: "GET" });
  },

  // 2. 获取可用回测策略
  async fetchStrategies() {
    return safeFetch("/api/v1/backtest/strategies", { method: "GET" });
  },

  // 3. 妙想智能选股舱
  async stockScreen(keyword) {
    return safeFetch("/api/v1/miaoxiang/stock-screen", {
      method: "POST",
      body: JSON.stringify({ keyword, page_no: 1, page_size: 20 })
    });
  },

  // 4. 时序 K 线行情
  async fetchKlineData(stockCode, days = 120) {
    return safeFetch(`/api/v1/data/kline/${stockCode}?days=${days}`, { method: "GET" });
  },

  // 5. 技术指标分析快照
  async fetchTechnicalIndicators(stockCode, days = 120) {
    return safeFetch(`/api/v1/analysis/technical/${stockCode}?days=${days}`, { method: "GET" });
  },

  // 6. 板块资金流向
  async fetchFundFlow(sectorCode = "BK0425") {
    return safeFetch(`/api/v1/analysis/fund-flow/${sectorCode}`, { method: "GET" });
  },

  // 7. 时序情绪诊断数据
  async fetchSentimentHistory(stockCode, days = 90) {
    return safeFetch(`/api/v1/sentiment/history/${stockCode}?days=${days}`, { method: "GET" });
  },

  // 7.5 个股全景与 DeepSeek AI 推理
  async fetchStockOverviewAndDiagnosis(stockCode) {
    return safeFetch(`/api/v1/miaoxiang/stock-overview/${stockCode}?include_technical=true&include_sentiment=true`, { method: "GET" });
  },

  // 8. 向量化回测沙盒（直连真实后端，无假数据兜底）
  async runBacktest(params) {
    return safeFetch("/api/v1/backtest/run", {
      method: "POST",
      body: JSON.stringify(params)
    });
  },

  // 9. 模拟盘 - 获取账户信息
  async fetchPaperAccount() {
    return safeFetch("/api/v1/paper_trading/account", { method: "GET" });
  },

  // 10. 模拟盘 - 获取持仓
  async fetchPaperPositions() {
    return safeFetch("/api/v1/paper_trading/positions", { method: "GET" });
  },

  // 11. 模拟盘 - 委托下单
  async placePaperOrder(stockCode, action, quantity, price) {
    return safeFetch("/api/v1/paper_trading/order", {
      method: "POST",
      body: JSON.stringify({
        account_id: "demo_acc_888",
        stock_code: stockCode,
        action: action, // "BUY" or "SELL"
        quantity: parseInt(quantity),
        price: parseFloat(price)
      })
    });
  },

  // 12. 模拟盘 - 获取每日复盘日志
  async fetchPaperReview(date = null) {
    const url = date ? `/api/v1/paper_trading/review?date=${date}` : "/api/v1/paper_trading/review";
    return safeFetch(url, { method: "GET" });
  },

  // 13. 模拟盘 - 触发早盘风险筛查
  async triggerPreMarketScreening() {
    return safeFetch("/api/v1/paper_trading/pre-market-trigger", { method: "POST" });
  },

  // 14. 模拟盘 - 触发盘后复盘日志生成
  async triggerPostMarketReview() {
    return safeFetch("/api/v1/paper_trading/post-market-trigger", { method: "POST" });
  }
};

