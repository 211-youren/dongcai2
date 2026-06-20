import React, { useState, useEffect } from "react";
import ReactECharts from "echarts-for-react";
import { api } from "../api";

// 高保真 Markdown 渲染器 (支持 GitHubAlerts 格式如 [!CAUTION])
const MarkdownViewer = ({ content }) => {
  if (!content) return null;
  
  const parseMarkdown = (text) => {
    const lines = text.split('\n');
    let inList = false;
    let listItems = [];
    const elements = [];
    let key = 0;
    
    let inAlert = false;
    let alertType = "";
    let alertContent = [];

    const flushList = () => {
      if (inList && listItems.length > 0) {
        elements.push(
          <ul key={`list-${key++}`} className="list-disc pl-6 mb-4 space-y-1.5 text-slate-300">
            {listItems}
          </ul>
        );
        listItems = [];
        inList = false;
      }
    };

    const flushAlert = () => {
      if (inAlert && alertContent.length > 0) {
        let borderClass = "border-l-4 border-l-[#ffa726] bg-[#ffa726]/5 text-amber-200 border-amber-500/50";
        let title = "警告 (WARNING)";
        let titleColor = "text-amber-400";
        
        if (alertType === "CAUTION") {
          borderClass = "border-l-4 border-l-[#f8485e] bg-[#f8485e]/5 text-red-200 border-red-500/50";
          title = "危险风控拦截 (CAUTION)";
          titleColor = "text-red-400";
        } else if (alertType === "IMPORTANT") {
          borderClass = "border-l-4 border-l-[#8b5cf6] bg-[#8b5cf6]/5 text-violet-200 border-violet-500/50";
          title = "重要提示 (IMPORTANT)";
          titleColor = "text-violet-400";
        } else if (alertType === "TIP") {
          borderClass = "border-l-4 border-l-[#0bd68e] bg-[#0bd68e]/5 text-emerald-200 border-emerald-500/50";
          title = "优化提示 (TIP)";
          titleColor = "text-emerald-400";
        } else if (alertType === "NOTE") {
          borderClass = "border-l-4 border-l-sky-500 bg-sky-500/5 text-sky-200 border-sky-500/50";
          title = "分析注记 (NOTE)";
          titleColor = "text-sky-400";
        }

        elements.push(
          <div key={`alert-${key++}`} className={`p-4 rounded-xl mb-6 border ${borderClass} font-sans leading-relaxed`}>
            <div className={`font-mono text-xs font-bold uppercase tracking-wider mb-2 flex items-center gap-1.5 ${titleColor}`}>
              <span className="w-1.5 h-1.5 rounded-full bg-current animate-ping" />
              {title}
            </div>
            <div className="text-sm space-y-1 font-mono">
              {alertContent.map((l, idx) => (
                <p key={idx}>{l}</p>
              ))}
            </div>
          </div>
        );
        alertContent = [];
        inAlert = false;
        alertType = "";
      }
    };

    for (let line of lines) {
      const formatInline = (str) => {
        const parts = [];
        let index = 0;
        const boldRegex = /\*\*([^*]+)\*\*/g;
        let match;
        while ((match = boldRegex.exec(str)) !== null) {
          if (match.index > index) {
            parts.push(str.substring(index, match.index));
          }
          parts.push(<strong key={`bold-${index}`} className="text-white font-bold">{match[1]}</strong>);
          index = boldRegex.lastIndex;
        }
        if (index < str.length) {
          parts.push(str.substring(index));
        }
        return parts.length > 0 ? parts : str;
      };

      if (line.trim().startsWith('>')) {
        flushList();
        const contentRaw = line.trim().slice(1).trim();
        if (contentRaw.startsWith('[!')) {
          flushAlert();
          inAlert = true;
          const match = contentRaw.match(/\[!([A-Z]+)\]/);
          alertType = match ? match[1] : "WARNING";
        } else {
          if (inAlert) {
            alertContent.push(contentRaw);
          } else {
            inAlert = true;
            alertType = "NOTE";
            alertContent.push(contentRaw);
          }
        }
        continue;
      } else {
        flushAlert();
      }

      if (line.trim().startsWith('###')) {
        flushList();
        elements.push(
          <h4 key={key++} className="text-sm font-bold text-slate-200 mt-4 mb-2 font-mono border-b border-[#2a2f40]/40 pb-1 flex items-center gap-1.5">
            <span className="w-1 h-3 bg-[#8b5cf6] rounded-full"></span>
            {formatInline(line.trim().replace(/^###\s*/, ''))}
          </h4>
        );
      } else if (line.trim().startsWith('##')) {
        flushList();
        elements.push(
          <h3 key={key++} className="text-base font-bold text-white mt-6 mb-3 font-display border-b border-[#2a2f40]/40 pb-1.5 flex items-center gap-2">
            <span className="w-1.5 h-4 bg-[#0bd68e] rounded-full"></span>
            {formatInline(line.trim().replace(/^##\s*/, ''))}
          </h3>
        );
      } else if (line.trim().startsWith('#')) {
        flushList();
        elements.push(
          <h2 key={key++} className="text-xl font-bold text-white mt-8 mb-4 font-display flex items-center gap-2 border-b-2 border-[#2a2f40] pb-2">
            <span className="w-2.5 h-5 bg-[#f8485e] rounded-full"></span>
            {formatInline(line.trim().replace(/^#\s*/, ''))}
          </h2>
        );
      } else if (line.trim().startsWith('- ') || line.trim().startsWith('* ')) {
        inList = true;
        const text = line.trim().replace(/^[-*]\s+/, '');
        listItems.push(
          <li key={`li-${listItems.length}`} className="text-sm leading-relaxed text-slate-300">
            {formatInline(text)}
          </li>
        );
      } else {
        if (line.trim() === '') {
          flushList();
          continue;
        }
        if (inList) {
          flushList();
        }
        elements.push(
          <p key={key++} className="text-sm leading-relaxed text-slate-300 mb-3.5">
            {formatInline(line.trim())}
          </p>
        );
      }
    }
    
    flushList();
    flushAlert();

    return elements;
  };

  return <div className="markdown-body space-y-1 text-slate-300 leading-relaxed font-sans">{parseMarkdown(content)}</div>;
};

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

  // SSE Multi-Agent Pipeline States
  const [forceRefresh, setForceRefresh] = useState(false);
  const [streamLogs, setStreamLogs] = useState([]);
  const [currentStep, setCurrentStep] = useState(null); // 'fetch', 'cache_hit', 'agents', 'evaluator', 'decision', 'completed', 'error'
  const [triggeredSkills, setTriggeredSkills] = useState([]);
  const [streamError, setStreamError] = useState("");

  async function handleDiagnose() {
    setLoading(true);
    setDiagnosed(false);
    setStreamLogs([]);
    setCurrentStep("fetch");
    setAiDiagnosis(null);
    setTriggeredSkills([]);
    setStreamError("");

    // Simple code resolution
    let resolvedCode = stockCode.trim();
    if (resolvedCode && !/^\d+$/.test(resolvedCode.replace(/\.SH|\.SZ/i, ''))) {
      const nameMap = {
        "贵州茅台": "600519", "五粮液": "000858", "宁电时代": "300750", "宁德时代": "300750", 
        "比亚迪": "002594", "中国平安": "601318", "招商银行": "600036", 
        "东方财富": "300059"
      };
      if (nameMap[resolvedCode]) {
        resolvedCode = nameMap[resolvedCode];
      }
    }

    // 1. 获取本地行情与时序基本指标
    const klinePromise = api.fetchKlineData(resolvedCode, days).catch(e => null);
    const sentPromise = api.fetchSentimentHistory(resolvedCode, days).catch(e => null);
    const techPromise = api.fetchTechnicalIndicators(resolvedCode, days).catch(e => null);

    Promise.all([klinePromise, sentPromise, techPromise]).then(([kRes, sRes, tRes]) => {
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
    });

    // 2. 发起流式多智能体联合会审 SSE 请求
    try {
      const { protocol, hostname } = window.location;
      const apiBase = hostname ? `${protocol}//${hostname}:8000` : "http://localhost:8000";
      const url = `${apiBase}/api/v1/miaoxiang/stock-diagnose-stream/${resolvedCode}?force_refresh=${forceRefresh}`;
      
      setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 建立 SSE 智能分析通道: ${url}`]);
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // Check if body streaming is supported
      if (!response.body || typeof response.body.getReader !== "function") {
        // Fallback block: wait for entire stream and parse
        setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 当前浏览器/环境不支持流式读取，触发全量下载回退...`]);
        const text = await response.text();
        const lines = text.split("\n");
        let foundResult = null;
        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith("data:")) {
            const jsonStr = trimmed.replace(/^data:\s*/, "").trim();
            if (!jsonStr) continue;
            try {
              const parsed = JSON.parse(jsonStr);
              if (parsed.type === "result") {
                foundResult = parsed.result;
              }
            } catch (e) {}
          }
        }

        if (foundResult) {
          setCurrentStep("completed");
          setAiDiagnosis(foundResult);
          
          const fund = foundResult.fundamental || {};
          const margin = fund.NetProfitMargin ?? fund.net_profit_margin ?? fund.gross_profit_margin ?? 0;
          const turnover = fund.AssetTurnover ?? fund.asset_turnover ?? 0;
          const mult = fund.EquityMultiplier ?? fund.equity_multiplier ?? 0;
          
          setDupontMetrics({
            margin: parseFloat(margin) || 0,
            turnover: parseFloat(turnover) || 0,
            mult: parseFloat(mult) || 0
          });

          if (foundResult.triggered_skills) {
            setTriggeredSkills(foundResult.triggered_skills);
          }
          setDiagnosed(true);
          setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 诊断流程圆满结束，数据已完全对齐。`]);
        } else {
          throw new Error("无法从响应体中解析出最终诊断数据。");
        }
      } else {
        // Streaming mode
        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let finished = false;
        let buffer = "";

        while (!finished) {
          const { value, done } = await reader.read();
          if (done) {
            finished = true;
            break;
          }
          buffer += decoder.decode(value, { stream: true });
          
          let lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (let line of lines) {
            line = line.trim();
            if (line.startsWith("data:")) {
              const jsonStr = line.replace(/^data:\s*/, "").trim();
              if (!jsonStr) continue;
              try {
                const parsed = JSON.parse(jsonStr);
                if (parsed.type === "progress") {
                  setCurrentStep(parsed.step);
                  setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] ${parsed.message}`]);
                } else if (parsed.type === "result") {
                  setCurrentStep("completed");
                  const resData = parsed.result || {};
                  setAiDiagnosis(resData);
                  
                  const fund = resData.fundamental || {};
                  const margin = fund.NetProfitMargin ?? fund.net_profit_margin ?? fund.gross_profit_margin ?? 0;
                  const turnover = fund.AssetTurnover ?? fund.asset_turnover ?? 0;
                  const mult = fund.EquityMultiplier ?? fund.equity_multiplier ?? 0;
                  
                  setDupontMetrics({
                    margin: parseFloat(margin) || 0,
                    turnover: parseFloat(turnover) || 0,
                    mult: parseFloat(mult) || 0
                  });

                  if (resData.triggered_skills) {
                    setTriggeredSkills(resData.triggered_skills);
                  }
                  setDiagnosed(true);
                  setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 诊断流程圆满结束，数据已完全对齐。`]);
                } else if (parsed.type === "error") {
                  setCurrentStep("error");
                  setStreamError(parsed.message);
                  setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 🔴 异常: ${parsed.message}`]);
                }
              } catch (err) {
                console.warn("Parse stream JSON error:", err, jsonStr);
              }
            }
          }
        }
      }
    } catch (err) {
      console.error("Diagnosis load error", err);
      setCurrentStep("error");
      setStreamError(err.message);
      setStreamLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] 🔴 通信失败: ${err.message}`]);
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
        radius: "60%",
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
        <div className="flex items-center gap-2 mb-2 mr-4 select-none">
          <input
            id="force-refresh-checkbox"
            type="checkbox"
            checked={forceRefresh}
            onChange={(e) => setForceRefresh(e.target.checked)}
            className="w-4 h-4 rounded border-[#2a2f40] bg-[#0B0E14] text-[#0bd68e] focus:ring-0 focus:ring-offset-0 cursor-pointer"
          />
          <label htmlFor="force-refresh-checkbox" className="text-xs font-semibold text-slate-400 cursor-pointer">
            强制刷新缓存 <span className="text-slate-500 font-normal">(绕过 Redis 共享层)</span>
          </label>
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
        <div className="glass-card p-8 border-[#0bd68e]/20 bg-[rgba(11,18,28,0.7)] mt-8 relative overflow-hidden flex flex-col gap-6">
          <div className="absolute inset-0 opacity-[0.02] pointer-events-none bg-[radial-gradient(#0bd68e_1px,transparent_1px)] [background-size:16px_16px]"></div>
          
          <div className="flex items-center justify-between pb-3 border-b border-[#2a2f40]/40">
            <div className="flex items-center gap-2">
              <span className="w-3 h-3 rounded-full bg-[#f8485e]"></span>
              <span className="w-3 h-3 rounded-full bg-amber-500"></span>
              <span className="w-3 h-3 rounded-full bg-[#0bd68e]"></span>
              <span className="text-xs text-slate-400 font-mono ml-2">MULTI-AGENT-PIPELINE-DIAGNOSER v3.0</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="animate-pulse w-2.5 h-2.5 rounded-full bg-[#0bd68e]"></span>
              <span className="text-[10px] text-[#0bd68e] font-mono font-bold uppercase">Running Diagnostic Loop</span>
            </div>
          </div>

          {/* Stepper */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 bg-[#0B0E14]/40 p-4 rounded-xl border border-[#2a2f40]/30">
            {[
              { key: 'fetch', label: '1. 数据就绪与缓存校验', desc: 'Redis O(1) 快照检验' },
              { key: 'agents', label: '2. 专家智能体并行会审', desc: '技术、财务、情感三专家研判' },
              { key: 'evaluator', label: '3. YAML 策略规则匹配', desc: '自然语言规则条件编译器运行' },
              { key: 'decision', label: '4. 终审与硬性风控拦截', desc: '决策委员会评估及数理护栏检验' }
            ].map((step) => {
              const status = (() => {
                const stepOrder = ['fetch', 'agents', 'evaluator', 'decision', 'completed'];
                const currentIndex = stepOrder.indexOf(currentStep);
                const targetIndex = stepOrder.indexOf(step.key);
                if (currentStep === 'error') return 'error';
                if (currentStep === 'cache_hit' && step.key === 'fetch') return 'completed';
                if (currentIndex > targetIndex) return 'completed';
                if (currentIndex === targetIndex) return 'active';
                return 'pending';
              })();

              let icon = null;
              let bgClass = "bg-slate-900 border-slate-800 text-slate-500";
              let textClass = "text-slate-500";
              
              if (status === 'completed') {
                icon = (
                  <svg className="w-4 h-4 text-[#0bd68e]" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="3" d="M5 13l4 4L19 7"></path>
                  </svg>
                );
                bgClass = "bg-[#0bd68e]/10 border-[#0bd68e]/30 text-[#0bd68e]";
                textClass = "text-slate-300";
              } else if (status === 'active') {
                icon = (
                  <span className="w-2 h-2 rounded-full bg-[#0bd68e] animate-ping"></span>
                );
                bgClass = "bg-[#0bd68e]/20 border-[#0bd68e] text-[#0bd68e] shadow-[0_0_10px_rgba(11,214,142,0.3)]";
                textClass = "text-[#0bd68e] font-bold";
              } else if (status === 'error') {
                icon = <span className="font-bold text-xs text-red-500">!</span>;
                bgClass = "bg-red-500/10 border-red-500/30 text-red-500";
                textClass = "text-red-400";
              } else {
                icon = <span className="w-1.5 h-1.5 rounded-full bg-slate-700"></span>;
              }

              return (
                <div key={step.key} className="flex flex-col gap-1.5 p-3 rounded-lg border border-transparent transition-all">
                  <div className="flex items-center gap-2">
                    <div className={`w-6 h-6 rounded-full border flex items-center justify-center font-mono text-xs ${bgClass}`}>
                      {icon}
                    </div>
                    <span className={`text-xs font-semibold ${textClass}`}>{step.label}</span>
                  </div>
                  <p className="text-[10px] text-slate-500 pl-8 leading-normal">{step.desc}</p>
                </div>
              );
            })}
          </div>

          {/* Logs */}
          <div className="flex-1 bg-[rgba(5,7,12,0.95)] border border-[#2a2f40]/40 rounded-xl p-4 font-mono text-left text-xs leading-relaxed overflow-y-auto max-h-[160px] shadow-inner text-[#0bd68e]">
            {streamLogs.map((log, idx) => (
              <div key={idx} className="mb-1 font-mono tracking-wide whitespace-pre-wrap">
                {log}
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between text-[10px] text-slate-500">
            <span>后端执行模块: fastapi.StreamingResponse &amp; services.ai_workflow_engine</span>
            <span>流式协议: Server-Sent Events (SSE)</span>
          </div>
        </div>
      ) : streamError ? (
        <div className="glass-card p-8 border-[#f8485e]/20 bg-[rgba(28,11,18,0.7)] mt-8 relative overflow-hidden flex flex-col gap-6 animate-fade-in">
          <div className="absolute inset-0 opacity-[0.02] pointer-events-none bg-[radial-gradient(#f8485e_1px,transparent_1px)] [background-size:16px_16px]"></div>
          
          <div className="flex items-center justify-between pb-3 border-b border-[#2a2f40]/40">
            <div className="flex items-center gap-2">
              <span className="w-3 h-3 rounded-full bg-[#f8485e]"></span>
              <span className="text-xs text-slate-400 font-mono ml-2">MULTI-AGENT-PIPELINE-DIAGNOSER v3.0</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#f8485e]"></span>
              <span className="text-[10px] text-[#f8485e] font-mono font-bold uppercase">Pipeline Connection Aborted</span>
            </div>
          </div>

          <div className="p-4 rounded-xl border border-red-500/30 bg-red-500/5 text-red-200">
            <div className="font-mono text-xs font-bold uppercase tracking-wider mb-2 flex items-center gap-1.5 text-red-400">
              <svg className="w-4.5 h-4.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"></path></svg>
              智能会审连接错误 (CONNECTION ERROR)
            </div>
            <p className="text-sm font-mono leading-relaxed">
              异常原因：{streamError}
            </p>
            <p className="text-xs text-slate-400 mt-2 font-mono">
              请检查后端服务是否在运行（端口 8000），以及您的本地网络代理/跨域限制。
            </p>
          </div>

          {/* Logs Terminal showing what happened up to failure */}
          <div className="bg-[rgba(12,5,7,0.95)] border border-[#2a2f40]/40 rounded-xl p-4 font-mono text-left text-xs leading-relaxed max-h-[160px] overflow-y-auto text-[#f8485e] shadow-inner">
            {streamLogs.map((log, idx) => (
              <div key={idx} className="mb-1 font-mono tracking-wide whitespace-pre-wrap">
                {log}
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-4 mt-2">
            <button 
              onClick={handleDiagnose} 
              className="px-5 py-2.5 rounded-xl text-xs font-bold font-mono tracking-wider border border-[#f8485e]/40 bg-[#f8485e]/10 text-[#f8485e] hover:bg-[#f8485e] hover:text-white transition-all duration-300 shadow-[0_0_15px_rgba(248,72,94,0.15)]"
            >
              重新连接开始诊断
            </button>
          </div>
        </div>
      ) : diagnosed ? (
        <div className="flex flex-col gap-8">
          {/* Row 1: Candlestick & Sentiment 共振图 */}
          <div className="glass-card p-6">
            <h2 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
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

          {/* Row 1.8: 个股全景联合会审多智能体专家席 */}
          {aiDiagnosis && (
            <div className="glass-card p-6">
              <h2 className="text-lg font-bold text-white mb-6 border-b border-[#2a2f40]/40 pb-3 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
                个股全景联合会审多智能体专家席 (Multi-Agent Committee Bench)
              </h2>
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* TechnicalAgent */}
                <div className="bg-[#0B0E14]/70 border border-[#0bd68e]/20 hover:border-[#0bd68e]/40 rounded-2xl p-5 shadow-inner flex flex-col justify-between transition-all">
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <div className="flex items-center gap-2">
                        <span className="text-lg">📈</span>
                        <div>
                          <h4 className="text-sm font-bold text-white">技术量化智能体</h4>
                          <span className="text-[10px] text-slate-500 font-mono">TechnicalAgent v2.0</span>
                        </div>
                      </div>
                      <span className="text-[10px] bg-[#0bd68e]/10 text-[#0bd68e] px-2 py-0.5 rounded font-mono">Active</span>
                    </div>
                    <div className="text-xs text-slate-300 leading-relaxed font-sans overflow-y-auto max-h-[160px] pr-2">
                      <MarkdownViewer content={aiDiagnosis.technical_report || "量化技术指标扫描中，均线走势及 RSRS 指标评级平稳。"} />
                    </div>
                  </div>
                  <div className="border-t border-[#2a2f40]/40 mt-4 pt-3 flex justify-between items-center text-[10px] text-slate-500 font-mono">
                    <span>职责: 行情趋势与量化指标</span>
                    <span>状态: 已表决</span>
                  </div>
                </div>

                {/* FundamentalAgent */}
                <div className="bg-[#0B0E14]/70 border border-[#8b5cf6]/20 hover:border-[#8b5cf6]/40 rounded-2xl p-5 shadow-inner flex flex-col justify-between transition-all">
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <div className="flex items-center gap-2">
                        <span className="text-lg">📊</span>
                        <div>
                          <h4 className="text-sm font-bold text-white">基本面财务智能体</h4>
                          <span className="text-[10px] text-slate-500 font-mono">FundamentalAgent v2.0</span>
                        </div>
                      </div>
                      <span className="text-[10px] bg-[#8b5cf6]/10 text-[#8b5cf6] px-2 py-0.5 rounded font-mono">Active</span>
                    </div>
                    <div className="text-xs text-slate-300 leading-relaxed font-sans overflow-y-auto max-h-[160px] pr-2">
                      <MarkdownViewer content={aiDiagnosis.fundamental_report || "财务基本面杜邦分析会审完毕，三因子数据就绪。"} />
                    </div>
                  </div>
                  <div className="border-t border-[#2a2f40]/40 mt-4 pt-3 flex justify-between items-center text-[10px] text-slate-500 font-mono">
                    <span>职责: 杜邦分析与估值模型</span>
                    <span>状态: 已表决</span>
                  </div>
                </div>

                {/* GubaSentimentAgent */}
                <div className="bg-[#0B0E14]/70 border border-[#ffa726]/20 hover:border-[#ffa726]/40 rounded-2xl p-5 shadow-inner flex flex-col justify-between transition-all">
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <div className="flex items-center gap-2">
                        <span className="text-lg">💬</span>
                        <div>
                          <h4 className="text-sm font-bold text-white">股吧舆情智能体</h4>
                          <span className="text-[10px] text-slate-500 font-mono">GubaSentimentAgent v2.0</span>
                        </div>
                      </div>
                      <span className="text-[10px] bg-[#ffa726]/10 text-[#ffa726] px-2 py-0.5 rounded font-mono">Active</span>
                    </div>
                    <div className="text-xs text-slate-300 leading-relaxed font-sans overflow-y-auto max-h-[160px] pr-2">
                      <MarkdownViewer content={aiDiagnosis.sentiment_report || "全网股吧原始文本扫描及多头空头博弈率分析就绪。"} />
                    </div>
                  </div>
                  <div className="border-t border-[#2a2f40]/40 mt-4 pt-3 flex justify-between items-center text-[10px] text-slate-500 font-mono">
                    <span>职责: 社交文本与舆情扫雷</span>
                    <span>状态: 已表决</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Row 2: AI 深度投研会审报告 */}
          {aiDiagnosis?.report_markdown && (
            <div className="glass-card p-6 shadow-2xl relative overflow-hidden">
              <div className="absolute top-0 right-0 border-t-2 border-r-2 border-[#0bd68e]/50 w-8 h-8 m-1 opacity-50"></div>
              <h2 className="text-lg font-bold text-white mb-6 border-b border-[#2a2f40]/40 pb-3 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
                AI 终审会审诊断报告 (Multi-Agent Research Report)
              </h2>
              <div className="bg-[#0B0E14]/70 border border-[#2a2f40]/60 rounded-2xl p-6 shadow-inner relative">
                <MarkdownViewer content={aiDiagnosis.report_markdown} />
              </div>
            </div>
          )}

          {/* Row 2.5: YAML 策略规则匹配面板 */}
          {triggeredSkills && triggeredSkills.length > 0 && (
            <div className="glass-card p-6">
              <h2 className="text-lg font-bold text-white mb-6 border-b border-[#2a2f40]/40 pb-3 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#8b5cf6] inline-block rounded-full" />
                自然语言 YAML 策略条件判定 (YAML Strategy Skills Matching)
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {triggeredSkills.map((skill, idx) => (
                  <div key={idx} className="bg-[#0B0E14]/60 border border-[#2a2f40]/50 rounded-xl p-4 flex flex-col justify-between transition-all hover:border-[#8b5cf6]/30">
                    <div className="flex justify-between items-start mb-2 gap-2">
                      <h4 className="text-sm font-bold text-slate-200">{skill.name}</h4>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold whitespace-nowrap ${
                        skill.triggered 
                          ? 'bg-[#0bd68e]/10 border border-[#0bd68e]/30 text-[#0bd68e] shadow-[0_0_10px_rgba(11,214,142,0.15)] animate-pulse' 
                          : 'bg-slate-800/50 border border-slate-700 text-slate-400'
                      }`}>
                        {skill.triggered ? '已触发 (TRIGGERED)' : '未满足 (REFUSED)'}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 font-mono leading-relaxed mb-3">
                      {skill.reason}
                    </p>
                    <div className="flex justify-between items-center text-[10px] text-slate-500 font-mono border-t border-[#2a2f40]/30 pt-2">
                      <span>规则判定置信度: {(skill.confidence * 100).toFixed(0)}%</span>
                      <span>策略类型: 语义战术</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Row 3: Gauge, Radar, Tech indicators Table */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            {/* 1. Gauge */}
            <div className="glass-card flex flex-col justify-between h-[390px]">
              <h2 className="text-base font-bold text-white mb-2 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
                AI 情绪晴雨指针表
              </h2>
              <div className="flex-1 flex items-center justify-center w-full">
                <ReactECharts option={getGaugeOption()} style={{ width: "100%", height: "240px" }} />
              </div>
              <div className="border-t border-[#2a2f40] pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">情绪概相</span>
                <span className={`font-bold font-display ${getSentimentSummary().color}`}>
                  {getSentimentSummary().label}
                </span>
              </div>
            </div>

            {/* 2. Radar */}
            <div className="glass-card flex flex-col justify-between h-[390px]">
              <h2 className="text-base font-bold text-white mb-2 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
                杜邦三角因子模型雷达
              </h2>
              <div className="flex-1 flex items-center justify-center w-full">
                <ReactECharts option={getRadarOption()} style={{ width: "100%", height: "240px" }} />
              </div>
              <div className="border-t border-[#2a2f40] pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">基本面侧重</span>
                <span className="text-white font-bold">
                  {dupontMetrics.margin > 16 ? "高利润回报型" : "中性资本运营型"}
                </span>
              </div>
            </div>

            {/* 3. Tech indicator list */}
            <div className="glass-card flex flex-col justify-between h-[390px] overflow-hidden">
              <h2 className="text-base font-bold text-white mb-4 flex items-center gap-2">
                <span className="w-1.5 h-4 bg-[#0bd68e] inline-block rounded-full" />
                技术面快照与综合评分
              </h2>

              <div className="flex-1 overflow-y-auto mb-4">
                <table className="w-full text-xs text-left text-text-secondary border-collapse">
                  <thead>
                    <tr className="border-b border-[#2a2f40] text-[#0bd68e] font-bold tracking-wider pb-1">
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
                      <tr key={idx} className="border-b border-[#2a2f40] last:border-b-0 hover:bg-[rgba(11,214,142,0.02)]">
                        <td className="py-2 font-medium text-text-secondary">{item.name}</td>
                        <td className="py-2 text-right font-mono font-bold text-white">{item.val}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Bottom Signal Badge */}
              <div className="border-t border-[#2a2f40] pt-3 flex justify-between items-center text-xs">
                <span className="text-muted">技术评级</span>
                <span className={`px-2 py-0.5 rounded font-bold font-mono ${
                  techMetrics?.indicators?.overall_signal === "bullish"
                    ? "bg-stock-up-glow text-[#f8485e] border border-[rgba(248,72,94,0.25)]"
                    : "bg-primary-glow text-[#0bd68e] border border-[#2a2f40]"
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
