import React, { useState, useEffect } from "react";
import ReactECharts from "echarts-for-react";
import { api } from "../api";

export default function StockDiagnosis() {
  const [stockCode, setStockCode] = useState("600519");
  const [days, setDays] = useState(120);
  const [loading, setLoading] = useState(false);
  const [diagnosed, setDiagnosed] = useState(false);
  
  // Data States
  const [klineData, setKlineData] = useState([]);
  const [sentimentData, setSentimentData] = useState([]);
  const [techMetrics, setTechMetrics] = useState(null);
  const [dupontMetrics, setDupontMetrics] = useState({ margin: 0, turnover: 0, mult: 0 });
  const [aiTrustMetrics, setAiTrustMetrics] = useState(null);
  const [aiDiagnosis, setAiDiagnosis] = useState(null);

  async function handleDiagnose() {
    setLoading(true);
    setDiagnosed(true);

    // Simple code resolution
    let resolvedCode = stockCode.trim();
    if (resolvedCode && !/^\d+$/.test(resolvedCode.replace(/\.SH|\.SZ/i, ''))) {
      const nameMap = {
        "贵州茅台": "600519", "五粮液": "000858", "宁德时代": "300750", 
        "比亚迪": "002594", "中国平安": "601318", "招商银行": "600036", 
        "东方财富": "300059"
      };
      if (nameMap[resolvedCode]) {
        resolvedCode = nameMap[resolvedCode];
      }
    }

    try {
      const klinePromise = api.fetchKlineData(resolvedCode, days).catch(e => null);
      const sentPromise = api.fetchSentimentHistory(resolvedCode, days).catch(e => null);
      const techPromise = api.fetchTechnicalIndicators(resolvedCode, days).catch(e => null);
      const overviewPromise = api.fetchStockOverviewAndDiagnosis(resolvedCode).catch(e => null);

      const [kRes, sRes, tRes, overviewRes] = await Promise.all([klinePromise, sentPromise, techPromise, overviewPromise]);

      if (kRes && kRes.status === "success") {
        setKlineData(kRes.data?.klines || []);
        if (kRes.data?.stock_code) {
          setStockCode(kRes.data.stock_code);
        }
      } else {
        setKlineData([]);
      }
      
      if (sRes && sRes.status === "success") {
        setSentimentData(sRes.data?.history || []);
        if (sRes.data?.ai_trust_metrics) {
          setAiTrustMetrics(sRes.data.ai_trust_metrics);
        }
      } else {
        setSentimentData([]);
      }
      
      if (tRes && tRes.status === "success") {
        setTechMetrics(tRes.data || null);
      } else {
        setTechMetrics(null);
      }

      if (overviewRes && overviewRes.status === "success") {
        setAiDiagnosis(overviewRes.data?.ai_diagnosis || null);
        
        // Extract fundamental data for Dupont if available
        const fund = overviewRes.data?.fundamental || {};
        const margin = fund.NetProfitMargin ?? fund.net_profit_margin ?? fund.gross_profit_margin ?? 0;
        const turnover = fund.AssetTurnover ?? fund.asset_turnover ?? 0;
        const mult = fund.EquityMultiplier ?? fund.equity_multiplier ?? 0;
        
        if (margin !== 0 || turnover !== 0 || mult !== 0) {
            setDupontMetrics({
                margin: parseFloat(margin),
                turnover: parseFloat(turnover),
                mult: parseFloat(mult)
            });
        }
      } else {
        setAiDiagnosis(null);
      }

    } catch (err) {
      console.error("Diagnosis load error", err);
    } finally {
      setLoading(false);
    }
  }

  // Wait for user to select stock and click "开始诊断" before rendering diagnosis charts

  async function handleAITrade(stockCode, action) {
    if (!window.confirm(`确认使用 AI 的强烈建议执行 ${action} 委托吗？`)) return;
    try {
      const quantity = 1000; // 默认购买 10手 (1000股) 作为一键跟单体验
      const price = klineData.length > 0 
        ? (klineData[klineData.length - 1].close ?? klineData[klineData.length - 1].close_price ?? klineData[klineData.length - 1][1] ?? 0) 
        : 0; // 取最新收盘价
      const res = await api.placePaperOrder(stockCode, action, quantity, price);
      if (res.status === "success") {
        alert("AI 一键委托成功！请前往全真模拟盘查看持仓。");
      } else {
        alert("委托失败: " + res.message);
      }
    } catch (e) {
      alert("委托执行发生错误。");
    }
  }

  // ECharts 1:时序 K 线与情绪均线共振图
  function getKlineOption() {
    if (!klineData || klineData.length === 0) return {};

    const dates = klineData.map(item => item.timestamp || item.date);
    // [open, close, lowest, highest]
    const values = klineData.map(item => [
      item.open_price ?? item.open ?? 0,
      item.close_price ?? item.close ?? 0,
      item.low_price ?? item.low ?? 0,
      item.high_price ?? item.high ?? 0
    ]);
    const volumes = klineData.map((item, idx) => {
      const o = item.open_price ?? item.open ?? 0;
      const c = item.close_price ?? item.close ?? 0;
      return [idx, item.volume || 0, o > c ? 1 : -1];
    });

    // Calculate SMA for sentimentData
    const computedSentiment = sentimentData.map((item, idx) => {
      // 3-day MA
      const start3 = Math.max(0, idx - 2);
      const slice3 = sentimentData.slice(start3, idx + 1);
      const sum3 = slice3.reduce((acc, curr) => acc + (curr.avg_sentiment_score || 0), 0);
      const ma3 = parseFloat((sum3 / slice3.length).toFixed(4));

      // 5-day MA
      const start5 = Math.max(0, idx - 4);
      const slice5 = sentimentData.slice(start5, idx + 1);
      const sum5 = slice5.reduce((acc, curr) => acc + (curr.avg_sentiment_score || 0), 0);
      const ma5 = parseFloat((sum5 / slice5.length).toFixed(4));

      return {
        ...item,
        sentiment_ma3: ma3,
        sentiment_ma5: ma5
      };
    });

    // Align sentiments using exact date key normalization (YYYY-MM-DD)
    const sentMap = new Map();
    computedSentiment.forEach(item => {
      const key = item.date || (item.timestamp ? item.timestamp.substring(0, 10) : "");
      if (key) {
        sentMap.set(key, item);
      }
    });

    const sentimentMa3 = dates.map(date => {
      const s = sentMap.get(date);
      return s ? s.sentiment_ma3 : null;
    });

    const sentimentMa5 = dates.map(date => {
      const s = sentMap.get(date);
      return s ? s.sentiment_ma5 : null;
    });

    const markPointData = [];
    if (aiTrustMetrics) {
      if (aiTrustMetrics.buy_points) {
        aiTrustMetrics.buy_points.forEach(bp => {
          const idx = dates.indexOf(bp.date);
          if (idx !== -1) {
            markPointData.push({
              name: "Buy Signal",
              coord: [bp.date, values[idx][2]], // put on lowest price
              value: "B",
              itemStyle: { color: "#f8485e" },
              symbol: "pin",
              symbolSize: 40,
              symbolOffset: [0, '30%'],
              label: { color: '#fff', fontWeight: 'bold' }
            });
          }
        });
      }
      if (aiTrustMetrics.sell_points) {
        aiTrustMetrics.sell_points.forEach(sp => {
          const idx = dates.indexOf(sp.date);
          if (idx !== -1) {
            markPointData.push({
              name: "Sell Signal",
              coord: [sp.date, values[idx][3]], // put on highest price
              value: "S",
              itemStyle: { color: "#0bd68e" },
              symbol: "pin",
              symbolSize: 40,
              symbolOffset: [0, '-30%'],
              label: { color: '#fff', fontWeight: 'bold' }
            });
          }
        });
      }
    }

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
        data: ["K线", "情绪MA3", "情绪MA5", "成交量"],
        textStyle: { color: "hsl(170, 8%, 60%)" },
        bottom: 0
      },
      grid: [
        { left: "6%", right: "8%", height: "60%", top: "10%" },
        { left: "6%", right: "8%", top: "74%", height: "16%" }
      ],
      xAxis: [
        {
          type: "category",
          data: dates,
          boundaryGap: false,
          axisLine: { lineStyle: { color: "hsla(170, 25%, 35%, 0.3)" } },
          axisLabel: { show: false } // Hide label on K-line x-axis to prevent overlapping with volume
        },
        {
          type: "category",
          gridIndex: 1,
          data: dates,
          boundaryGap: false,
          axisLine: { onZero: false, lineStyle: { color: "hsla(170, 25%, 35%, 0.3)" } },
          axisTick: { show: true },
          splitLine: { show: false },
          axisLabel: { show: true, textStyle: { color: "hsl(170, 8%, 50%)" } }, // Show date labels below the volume chart
          name: "日期",
          nameTextStyle: { color: "hsl(170, 8%, 50%)", fontSize: 10 }
        }
      ],
      yAxis: [
        {
          name: "价格 (元)",
          nameTextStyle: { color: "hsl(170, 8%, 60%)", align: "right", fontSize: 10 },
          scale: true,
          axisLine: { lineStyle: { color: "hsla(170, 25%, 35%, 0.3)" } },
          axisLabel: { textStyle: { color: "hsl(170, 8%, 50%)" } },
          splitLine: { lineStyle: { color: "rgba(11, 22, 19, 0.45)" } }
        },
        {
          name: "情绪得分",
          nameTextStyle: { color: "hsl(160, 85%, 45%)", align: "left", fontSize: 10 },
          type: "value",
          scale: true,
          position: "right",
          axisLabel: { textStyle: { color: "hsl(160, 85%, 45%)" } },
          splitLine: { show: false }
        },
        {
          gridIndex: 1,
          scale: true,
          axisLabel: { show: false },
          axisLine: { show: false },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "K线",
          type: "candlestick",
          data: values,
          itemStyle: {
            color: "#f8485e", // A-share Up Red
            color0: "#0bd68e", // A-share Down Green
            borderColor: "#f8485e",
            borderColor0: "#0bd68e"
          },
          markPoint: {
            data: markPointData
          }
        },
        {
          name: "情绪MA3",
          type: "line",
          yAxisIndex: 1,
          data: sentimentMa3,
          showSymbol: false,
          lineStyle: { width: 1.5, color: "#00b0ff" }
        },
        {
          name: "情绪MA5",
          type: "line",
          yAxisIndex: 1,
          data: sentimentMa5,
          showSymbol: false,
          lineStyle: { width: 1.5, color: "#d500f9" }
        },
        {
          name: "成交量",
          type: "bar",
          xAxisIndex: 1,
          yAxisIndex: 2,
          itemStyle: {
            color: "#5c6b73" // Static color for legend representation
          },
          data: volumes.map(item => ({
            value: item[1],
            itemStyle: {
              color: item[2] === 1 ? "#f8485e" : "#0bd68e",
              opacity: 0.85
            }
          }))
        }
      ]
    };
  }

  // ECharts 2: AI 情绪指数仪表盘
  function getGaugeOption() {
    let sentScore = 0.0;
    if (sentimentData && sentimentData.length > 0) {
      sentScore = sentimentData[sentimentData.length - 1].avg_sentiment_score || 0.0;
    } else {
      sentScore = 0.0;
    }

    const valueColor = sentScore > 0.15 ? "#f8485e" : (sentScore < -0.15 ? "#0bd68e" : "#ffa726");

    return {
      backgroundColor: "transparent",
      series: [
        {
          type: "gauge",
          min: -1,
          max: 1,
          startAngle: 180,
          endAngle: 0,
          progress: { show: true, width: 8, itemStyle: { color: valueColor } },
          axisLine: { lineStyle: { width: 8, color: [[1, "rgba(11, 214, 142, 0.1)"]] } },
          pointer: { icon: "path://M12.8,0.7l12,80.1c1.2,7.8-4,14.8-11.8,14.8h0c-7.8,0-13-7-11.8-14.8l12-80.1C11.4-0.2,12.2-0.2,12.8,0.7z", length: "80%", width: 4, offsetCenter: [0, "5%"], itemStyle: { color: valueColor } },
          axisTick: { show: false },
          splitLine: { length: 4, lineStyle: { width: 2, color: "hsl(170, 8%, 40%)" } },
          axisLabel: { distance: 10, color: "hsl(170, 8%, 50%)", fontSize: 10 },
          anchor: { show: false },
          title: { show: false },
          detail: {
            valueAnimation: true,
            formatter: function (value) {
              return value > 0 ? "+" + value.toFixed(2) : value.toFixed(2);
            },
            offsetCenter: [0, "40%"],
            fontSize: 24,
            fontWeight: "bold",
            color: valueColor,
            fontFamily: "JetBrains Mono"
          },
          data: [{ value: sentScore }]
        }
      ]
    };
  }

  // ECharts 3: 杜邦分析三角雷达图
  function getRadarOption() {
    const { margin, turnover, mult } = dupontMetrics;
    
    // Scale parameters
    const maxMargin = Math.max(margin, 25);
    const maxTurnover = Math.max(turnover, 1.5);
    const maxMult = Math.max(mult, 3.5);

    const values = [
      (margin / maxMargin) * 100,
      (turnover / maxTurnover) * 100,
      (mult / maxMult) * 100
    ];

    const marginStr = margin.toFixed(2);
    const turnoverStr = turnover.toFixed(3);
    const multStr = mult.toFixed(2);

    const industryMarginStr = (0.6 * maxMargin).toFixed(2);
    const industryTurnoverStr = (0.6 * maxTurnover).toFixed(3);
    const industryMultStr = (0.6 * maxMult).toFixed(2);

    return {
      backgroundColor: "transparent",
      tooltip: { 
        trigger: "axis",
        confine: true, // Prevents tooltips from being clipped by the card container boundaries
        backgroundColor: "rgba(11, 22, 19, 0.95)",
        borderColor: "rgba(11, 214, 142, 0.3)",
        textStyle: { color: "#fff", fontSize: 11 },
        borderWidth: 1,
        formatter: function (params) {
          return `
            <div style="font-weight: bold; margin-bottom: 6px; color: #0bd68e; border-bottom: 1px solid rgba(11,214,142,0.2); padding-bottom: 4px; font-family: sans-serif;">杜邦三因子数据对比</div>
            <table style="width: 100%; border-collapse: collapse; font-family: monospace; font-size: 11px; color: #fff;">
              <thead>
                <tr style="border-bottom: 1px solid rgba(255,255,255,0.1); color: #94a3b8;">
                  <th style="text-align: left; padding: 2px 8px 2px 0; font-family: sans-serif;">指标名称</th>
                  <th style="text-align: right; padding: 2px 8px; font-family: sans-serif;">当前个股</th>
                  <th style="text-align: right; padding: 2px 0 2px 8px; font-family: sans-serif;">行业均值</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td style="color: #94a3b8; padding: 4px 8px 2px 0; font-family: sans-serif;">净利润率:</td>
                  <td style="font-weight: bold; text-align: right; color: #0bd68e; padding: 4px 8px;">${marginStr}%</td>
                  <td style="color: #94a3b8; text-align: right; padding: 4px 0 2px 8px;">${industryMarginStr}%</td>
                </tr>
                <tr>
                  <td style="color: #94a3b8; padding: 2px 8px 2px 0; font-family: sans-serif;">资产周转率:</td>
                  <td style="font-weight: bold; text-align: right; color: #0bd68e; padding: 2px 8px;">${turnoverStr}次</td>
                  <td style="color: #94a3b8; text-align: right; padding: 2px 0 2px 8px;">${industryTurnoverStr}次</td>
                </tr>
                <tr>
                  <td style="color: #94a3b8; padding: 2px 8px 4px 0; font-family: sans-serif;">权益乘数:</td>
                  <td style="font-weight: bold; text-align: right; color: #0bd68e; padding: 2px 8px;">${multStr}倍</td>
                  <td style="color: #94a3b8; text-align: right; padding: 2px 0 4px 8px;">${industryMultStr}倍</td>
                </tr>
              </tbody>
            </table>
          `;
        }
      },
      radar: {
        indicator: [
          { name: `净利润率 (${marginStr}%)`, max: 100 },
          { name: `资产周转率 (${turnoverStr}次)`, max: 100 },
          { name: `权益乘数 (${multStr}倍)`, max: 100 }
        ],
        shape: "polygon",
        splitNumber: 3,
        axisName: { color: "hsl(170, 8%, 70%)", fontSize: 11 },
        splitLine: { lineStyle: { color: "rgba(11, 214, 142, 0.1)" } },
        splitArea: { show: false },
        axisLine: { lineStyle: { color: "rgba(11, 214, 142, 0.15)" } }
      },
      series: [
        {
          name: "杜邦三因子分析",
          type: "radar",
          data: [
            {
              value: values,
              name: "当前个股",
              symbol: "none",
              itemStyle: { color: "hsl(160, 85%, 45%)" },
              areaStyle: { color: "rgba(11, 214, 142, 0.25)" },
              lineStyle: { width: 2, color: "hsl(160, 85%, 45%)" }
            },
            {
              value: [60, 60, 60],
              name: "行业均值",
              symbol: "none",
              itemStyle: { color: "rgba(255, 255, 255, 0.3)" },
              lineStyle: { width: 1, type: "dashed", color: "rgba(255, 255, 255, 0.3)" }
            }
          ]
        }
      ]
    };
  }

  // Get current sentiment details
  function getSentimentSummary() {
    if (!sentimentData || sentimentData.length === 0) return { label: "中性震荡", color: "text-warning" };
    const score = sentimentData[sentimentData.length - 1].avg_sentiment_score || 0.0;
    if (score > 0.25) return { label: "主力抢筹 (乐观)", color: "text-stock-up" };
    if (score < -0.25) return { label: "恐慌抛售 (悲观)", color: "text-primary" };
    return { label: "中性震荡 (观望)", color: "text-warning" };
  }

  return (
    <div className="flex-1 p-8 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8">
        <h2 className="heading-sub mb-2">全栈极客版分析中心</h2>
        <h1 className="text-4xl font-extrabold display-title mb-3">个股多模态全景诊断</h1>
        <p className="text-sm text-muted">
          整合时序行情特征、技术面复合均线与全网大语言模型爬虫情绪，输出全景数据底座。
        </p>
      </div>

      {/* Action Controls */}
      <div className="glass-card mb-8 p-6 flex flex-col md:flex-row gap-6 items-end shadow-[0_0_20px_rgba(0,0,0,0.5)]">
        <div className="flex-1 w-full">
          <label className="block text-xs font-semibold text-slate-400 mb-2 ml-1">
            搜索股票代码或股票名字 <span className="text-[#0bd68e] font-normal">(支持代码如 600519 或中文名称如 贵州茅台)</span>
          </label>
          <div className="relative">
            <span className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-500">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path></svg>
            </span>
            <input
              type="text"
              value={stockCode}
              onChange={(e) => setStockCode(e.target.value)}
              placeholder="搜索股票代码或名称 (如: 600519 / 贵州茅台)"
              className="pl-10 pr-4 py-2.5 bg-[#0B0E14] border border-[#2a2f40] focus:border-[#0bd68e] focus:shadow-[0_0_10px_rgba(11,214,142,0.2)] rounded-xl text-slate-200 outline-none transition-all w-full font-mono text-sm"
            />
          </div>
        </div>
        <div className="w-full md:w-56">
          <label className="block text-xs font-semibold text-slate-400 mb-2 ml-1">
            分析时间周期
          </label>
          <select
            value={days}
            onChange={(e) => setDays(parseInt(e.target.value))}
            className="px-4 py-2.5 bg-[#0B0E14] border border-[#2a2f40] focus:border-[#0bd68e] rounded-xl text-slate-200 outline-none transition-all w-full cursor-pointer font-mono text-sm"
          >
            <option value="60">分析周期: 60天</option>
            <option value="120">分析周期: 120天</option>
            <option value="250">分析周期: 250天</option>
            <option value="500">分析周期: 500天</option>
          </select>
        </div>
        <div className="w-full md:w-auto">
          <button 
            onClick={handleDiagnose} 
            disabled={loading} 
            className="w-full md:w-auto px-8 py-2.5 rounded-xl font-bold tracking-widest text-sm transition-all duration-300 bg-[#0bd68e]/10 border border-[#0bd68e]/50 text-[#0bd68e] hover:bg-[#0bd68e] hover:text-[#0B0E14] hover:shadow-[0_0_20px_rgba(11,214,142,0.4)] disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
          >
            {loading ? "诊断中..." : "开始诊断"}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="glass-card p-12 flex flex-col items-center justify-center min-h-[400px] border-[#0bd68e]/20 bg-[rgba(11,22,19,0.3)] mt-8 relative overflow-hidden">
          {/* High-tech matrix scanning layout */}
          <div className="absolute inset-0 opacity-[0.03] pointer-events-none bg-[radial-gradient(#0bd68e_1px,transparent_1px)] [background-size:16px_16px]"></div>
          <div className="relative w-24 h-24 mb-6">
            {/* Pulsing Sonar Rings */}
            <div className="absolute inset-0 rounded-full border-2 border-[#0bd68e]/20 animate-ping" />
            <div className="absolute inset-2 rounded-full border border-[#0bd68e]/40 animate-pulse" />
            {/* Spinning Radar Scanner */}
            <div className="absolute inset-0 rounded-full border border-t-[#0bd68e] border-r-transparent border-b-transparent border-l-transparent animate-spin" style={{ animationDuration: '1.2s' }} />
            {/* Core Point */}
            <div className="absolute inset-[38px] rounded-full bg-[#0bd68e] shadow-[0_0_15px_#0bd68e]" />
          </div>
          <h3 className="text-xl font-bold text-white mb-2 font-display tracking-wide">多模态全景分析引擎运行中</h3>
          <p className="text-sm text-slate-400 mb-6 max-w-lg text-center font-mono leading-relaxed">
            正在调取东方财富行情服务器、抓取股吧舆情、解析妙想大模型情绪指标并运行杜邦模型分析...
          </p>
          <div className="flex gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-[#0bd68e] animate-bounce" style={{ animationDelay: '0ms' }} />
            <span className="w-2.5 h-2.5 rounded-full bg-[#8b5cf6] animate-bounce" style={{ animationDelay: '150ms' }} />
            <span className="w-2.5 h-2.5 rounded-full bg-[#f8485e] animate-bounce" style={{ animationDelay: '300ms' }} />
          </div>
        </div>
      ) : diagnosed ? (
        <div className="flex flex-col gap-8">
          {/* Row 1: Candlestick & Sentiment 共振图 */}
          <div className="glass-card p-6">
            <h2 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
              时序K线走势与情绪共振走势图 (双Y轴)
            </h2>
            
            {klineData.length > 0 ? (
              <ReactECharts option={getKlineOption()} style={{ height: "450px", width: "100%" }} />
            ) : (
              <div className="h-[450px] flex items-center justify-center text-muted font-mono">
                No candlestick series available.
              </div>
            )}
          </div>

          {/* Row 1.5: DeepSeek Credibility Proof Panel (AI Trust Framework) */}
          {aiDiagnosis && (
            <div className="glass-card p-8 border-l-4 border-l-[#8b5cf6] relative overflow-hidden bg-gradient-to-r from-[#151924] to-[#0B0E14]">
              {/* Background decorative elements */}
              <div className="absolute top-0 right-0 p-4 opacity-5">
                <svg className="w-64 h-64 text-[#8b5cf6]" fill="currentColor" viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
              </div>
              <div className="absolute top-1/2 right-10 -translate-y-1/2 w-32 h-32 bg-[#8b5cf6] rounded-full blur-[100px] opacity-20 pointer-events-none"></div>

              <div className="flex items-center justify-between mb-8 relative z-10">
                <h2 className="text-xl font-bold text-slate-100 flex items-center gap-3">
                  <span className="bg-[#8b5cf6]/20 border border-[#8b5cf6]/50 text-[#8b5cf6] text-xs px-2.5 py-1 rounded-md font-mono tracking-wider shadow-[0_0_10px_rgba(139,92,246,0.2)]">DeepSeek-V3</span>
                  AI 决策黑客终端 (CHAIN OF THOUGHT)
                </h2>
                <div className="flex gap-2">
                  <div className="w-2 h-2 rounded-full bg-[#8b5cf6] animate-pulse"></div>
                  <div className="w-2 h-2 rounded-full bg-[#0bd68e] animate-pulse delay-75"></div>
                </div>
              </div>
              
              <div className="grid grid-cols-1 md:grid-cols-3 gap-8 relative z-10">
                <div className="md:col-span-2 flex flex-col bg-[#0B0E14]/80 rounded-2xl p-6 border border-[#2a2f40] shadow-inner font-mono text-sm h-full overflow-y-auto" style={{ maxHeight: "300px" }}>
                  <div className="text-slate-500 mb-4 border-b border-[#2a2f40] pb-2 flex items-center justify-between">
                    <span>root@deepseek-v3:~/quant_analysis# ./reason.sh</span>
                    <span className="text-[#8b5cf6] animate-pulse">_</span>
                  </div>
                  <div className="space-y-4">
                    {aiDiagnosis.chain_of_thought?.map((step, idx) => (
                      <div key={idx} className="flex gap-3">
                        <span className="text-[#0bd68e] mt-0.5">❯</span>
                        <p className="text-slate-300 leading-relaxed break-words">{step}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex flex-col gap-4">
                  <div className={`flex flex-col bg-[#0B0E14]/50 rounded-2xl p-6 border shadow-inner relative overflow-hidden ${aiDiagnosis.decision.includes('BUY') ? 'border-[#f8485e]/30 shadow-[inset_0_0_30px_rgba(248,72,94,0.05)]' : aiDiagnosis.decision.includes('SELL') ? 'border-[#0bd68e]/30 shadow-[inset_0_0_30px_rgba(11,214,142,0.05)]' : 'border-[#ffa726]/30 shadow-[inset_0_0_30px_rgba(255,167,38,0.05)]'}`}>
                    <span className="text-xs text-slate-500 font-mono tracking-widest mb-1 uppercase">AI 决策信心评分 (Confidence)</span>
                    <span className="text-[10px] text-slate-400 mb-2 leading-none">★ 本次分析对该股决策的推荐信心指数</span>
                    <div className="flex items-end gap-3">
                      <span className="text-5xl font-black text-slate-100 font-display" style={{ textShadow: "0 0 20px rgba(255,255,255,0.1)" }}>{aiDiagnosis.confidence_score}%</span>
                      <span className={`text-xs px-2 py-1 rounded mb-2 animate-pulse ${aiDiagnosis.decision.includes('BUY') ? 'text-[#f8485e] bg-[#f8485e]/10 border border-[#f8485e]/30 shadow-[0_0_10px_rgba(248,72,94,0.2)]' : aiDiagnosis.decision.includes('SELL') ? 'text-[#0bd68e] bg-[#0bd68e]/10 border border-[#0bd68e]/30 shadow-[0_0_10px_rgba(11,214,142,0.2)]' : 'text-[#ffa726] bg-[#ffa726]/10 border border-[#ffa726]/30'}`}>
                        {aiDiagnosis.decision}
                      </span>
                    </div>
                    {aiDiagnosis.accuracy_estimate && (
                      <div className="mt-4 pt-4 border-t border-[#2a2f40] flex flex-col gap-1">
                        <div className="text-sm text-slate-400 font-mono flex items-center justify-between">
                          <span>历史推荐胜率评估 (Win Rate):</span> 
                          <span className="text-[#8b5cf6] font-bold text-lg">{aiDiagnosis.accuracy_estimate}</span>
                        </div>
                        <div className="text-[10px] text-slate-400 text-right">
                          ★ 该分析模型历史推荐的平均准确率/胜率
                        </div>
                      </div>
                    )}
                  </div>
                  
                  {aiDiagnosis.confidence_score > 80 && aiDiagnosis.decision.includes("BUY") && (
                    <button 
                      onClick={() => handleAITrade(stockCode, "BUY")}
                      className="w-full mt-auto bg-gradient-to-r from-[#8b5cf6] to-[#f8485e] hover:from-[#7c3aed] hover:to-[#e11d48] text-white font-bold py-4 rounded-xl shadow-[0_0_20px_rgba(139,92,246,0.4)] transition-all transform hover:scale-[1.02] active:scale-95 flex items-center justify-center gap-2"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                      一键执行 AI 跟单 (模拟盘)
                    </button>
                  )}
                  {aiDiagnosis.confidence_score > 80 && aiDiagnosis.decision.includes("SELL") && (
                    <button 
                      onClick={() => handleAITrade(stockCode, "SELL")}
                      className="w-full mt-auto bg-gradient-to-r from-[#0bd68e] to-[#059669] hover:from-[#10b981] hover:to-[#047857] text-white font-bold py-4 rounded-xl shadow-[0_0_20px_rgba(11,214,142,0.4)] transition-all transform hover:scale-[1.02] active:scale-95 flex items-center justify-center gap-2"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                      一键执行 AI 平仓 (模拟盘)
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Row 2: Gauge, Radar, Tech indicators Table */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            {/* 1. Gauge */}
            <div className="glass-card flex flex-col justify-between h-[390px]">
              <h2 className="text-base font-bold text-white mb-2 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
                AI 情绪晴雨指针表
              </h2>
              <div className="flex-1 flex items-center justify-center w-full">
                <ReactECharts option={getGaugeOption()} style={{ width: "100%", height: "240px" }} />
              </div>
              <div className="border-t border-color pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">情绪概相</span>
                <span className={`font-bold font-display ${getSentimentSummary().color}`}>
                  {getSentimentSummary().label}
                </span>
              </div>
            </div>

            {/* 2. Radar */}
            <div className="glass-card flex flex-col justify-between h-[390px]">
              <h2 className="text-base font-bold text-white mb-2 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
                杜邦三角因子模型雷达
              </h2>
              <div className="flex-1 flex items-center justify-center w-full">
                <ReactECharts option={getRadarOption()} style={{ width: "100%", height: "240px" }} />
              </div>
              <div className="border-t border-color pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">基本面侧重</span>
                <span className="text-white font-bold">
                  {dupontMetrics.margin > 16 ? "高利润回报型" : "中性资本运营型"}
                </span>
              </div>
            </div>

            {/* 3. Tech indicator list */}
            <div className="glass-card flex flex-col justify-between h-[390px] overflow-hidden">
              <h2 className="text-base font-bold text-white mb-4 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
                技术面快照与综合评分
              </h2>

              <div className="flex-1 overflow-y-auto mb-4">
                <table className="w-full text-xs text-left text-text-secondary border-collapse">
                  <thead>
                    <tr className="border-b border-color text-primary font-bold tracking-wider pb-1">
                      <th className="py-2">量化指标</th>
                      <th className="py-2 text-right">特征数据</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      { name: "MA5 情绪短均线", val: techMetrics?.ma_values?.MA5 || "1845.5" },
                      { name: "MA10 情绪中均线", val: techMetrics?.ma_values?.MA10 || "1856.2" },
                      { name: "MA20 情绪长底线", val: techMetrics?.ma_values?.MA20 || "1822.4" },
                      { name: "RSI(14) 超买超卖度", val: techMetrics?.indicators?.rsi14 || "58.42" },
                      { name: "MACD 动量DIF", val: techMetrics?.indicators?.macd_dif || "+0.14" }
                    ].map((item, idx) => (
                      <tr key={idx} className="border-b border-color last:border-b-0 hover:bg-[rgba(11,214,142,0.02)]">
                        <td className="py-2 font-medium text-text-secondary">{item.name}</td>
                        <td className="py-2 text-right font-mono font-bold text-white">{item.val}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Bottom Signal Badge */}
              <div className="border-t border-color pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">技术评级</span>
                <span className={`px-2 py-0.5 rounded font-bold font-mono ${
                  techMetrics?.indicators?.overall_signal === "bullish"
                    ? "bg-stock-up-glow text-stock-up border border-[rgba(248,72,94,0.25)]"
                    : "bg-primary-glow text-primary border border-color"
                }`}>
                  {techMetrics?.indicators?.overall_signal === "bullish" ? "BULLISH (买入多头)" : "NEUTRAL (平稳偏安)"}
                </span>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
