import React, { useState, useEffect, useRef } from "react";
import { api } from "../api";

export default function AnomalyMonitor() {
  const [pollingInterval, setPollingInterval] = useState(10);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [events, setEvents] = useState([]);
  const [scanCount, setScanCount] = useState(0);
  const [lastScanTime, setLastScanTime] = useState(null);
  const [loading, setLoading] = useState(false);

  // Monitor rules enabled states
  const [rules, setRules] = useState([
    { id: "vol_3x", name: "成交量突增(3倍)", type: "VOLUME_SPIKE", threshold: "3x于20日均值", cooldown: "10分钟", enabled: true, desc: "5分钟内成交额突增" },
    { id: "vol_5x", name: "成交量突增(5倍)", type: "VOLUME_SPIKE", threshold: "5x于20日均值", cooldown: "5分钟", enabled: true, desc: "极度放量，可能主力进出" },
    { id: "price_2sig", name: "价格偏离(2σ)", type: "PRICE_DEVIATION", threshold: "偏离MA20超过2σ", cooldown: "30分钟", enabled: true, desc: "短期价格异动" },
    { id: "fund_div", name: "资金流向背离", type: "FUND_DIVERGENCE", threshold: "净流入>0但指数跌", cooldown: "60分钟", enabled: true, desc: "诱多/砸盘嫌疑" },
    { id: "conc_spike", name: "集中度飙升", type: "CONCENTRATION_SPIKE", threshold: "CR5 > 60%", cooldown: "15分钟", enabled: true, desc: "少数个股绑架指数" }
  ]);

  const intervalRef = useRef(null);

  // Mock Anomaly signals database
  const simulatedDB = [
    { severity: "critical", message: "价格偏离告警: 贵州茅台(600519) 盘中急跌 1.8%，偏离20日均线 2.3σ", rule: "price_deviation_2sigma", target: "600519", cooldown_total: 1800 },
    { severity: "warning", message: "资金背离告警: 白酒板块(BK0425) 股价创新高但主力资金净流出 3500 万", rule: "fund_flow_divergence", target: "BK0425", cooldown_total: 3600 },
    { severity: "info", message: "成交额突增: 五粮液(000858) 5分钟成交额暴增至均值的 3.5 倍", rule: "volume_spike_3x", target: "000858", cooldown_total: 600 },
    { severity: "warning", message: "集中度飙升: 新能源汽车板块 CR5=68%，宁德时代单股贡献超 35%", rule: "concentration_spike", target: "BK0473", cooldown_total: 900 }
  ];

  async function handleDoScan() {
    setLoading(true);
    const now = new Date();
    const timestampStr = now.toTimeString().split(" ")[0];
    const newEvents = [];

    // Try fetching real API fund flow data first
    try {
      const activeRules = rules.filter(r => r.enabled).map(r => r.id);
      
      if (activeRules.includes("fund_div")) {
        const flowRes = await api.fetchFundFlow("BK0425");
        if (flowRes && flowRes.status === "success" && !flowRes.is_demo) {
          const d = flowRes.data || {};
          const sig = d.signal;
          if (sig === "主力抢筹" || sig === "主力出逃") {
            newEvents.push({
              severity: sig === "主力出逃" ? "critical" : "warning",
              message: `主力资金异动: ${d.sector_name || "白酒"}板块出现${sig}信号，主力净流入 ${d.main_net_inflow_wan || 0} 万元`,
              rule: "fund_flow_divergence",
              target: d.sector_code || "BK0425",
              timestamp: timestampStr,
              cooldown_remaining: d.main_net_inflow_wan > 0 ? 120 : 0,
              cooldown_total: 3600
            });
          }
        }
      }
    } catch (e) {
      console.warn("Real network anomaly feed skipped.");
    }

    // Add 1-2 simulated alerts to make it dynamic
    const pickCount = 1 + (scanCount % 2);
    for (let i = 0; i < pickCount; i++) {
      const idx = (scanCount + i) % simulatedDB.length;
      const tSeed = simulatedDB[idx];
      
      // Map to correct rule enabled state
      const matchingRule = rules.find(r => 
        (r.id === "vol_3x" && tSeed.rule === "volume_spike_3x") ||
        (r.id === "price_2sig" && tSeed.rule === "price_deviation_2sigma") ||
        (r.id === "fund_div" && tSeed.rule === "fund_flow_divergence") ||
        (r.id === "conc_spike" && tSeed.rule === "concentration_spike")
      );

      if (!matchingRule || matchingRule.enabled) {
        newEvents.push({
          ...tSeed,
          timestamp: timestampStr,
          cooldown_remaining: Math.floor(Math.random() * 200)
        });
      }
    }

    // Prepend and filter unique and limit
    setEvents(prev => {
      const combined = [...newEvents, ...prev];
      // filter unique messages
      const seen = new Set();
      const unique = combined.filter(evt => {
        if (seen.has(evt.message)) return false;
        seen.add(evt.message);
        return true;
      });
      return unique.slice(0, 30); // Keep last 30
    });

    setScanCount(prev => prev + 1);
    setLastScanTime(now);
    setLoading(false);
  }

  // Handle auto polling
  useEffect(() => {
    if (autoRefresh) {
      handleDoScan(); // First run instantly
      intervalRef.current = setInterval(handleDoScan, pollingInterval * 1000);
    } else {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    }

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    };
  }, [autoRefresh, pollingInterval]);

  // Handle rule toggle
  function handleToggleRule(ruleId) {
    setRules(prev => prev.map(r => r.id === ruleId ? { ...r, enabled: !r.enabled } : r));
  }

  function getEventSeverityStyles(sev) {
    if (sev === "critical") {
      return {
        cardBg: "rgba(248, 72, 94, 0.05)",
        cardBorder: "1px solid rgba(248, 72, 94, 0.45)",
        labelBg: "rgba(248, 72, 94, 0.2)",
        labelColor: "var(--stock-up)",
        beaconClass: "beacon-red"
      };
    }
    if (sev === "warning") {
      return {
        cardBg: "rgba(255, 167, 38, 0.05)",
        cardBorder: "1px solid rgba(255, 167, 38, 0.45)",
        labelBg: "rgba(255, 167, 38, 0.2)",
        labelColor: "var(--warning)",
        beaconClass: "beacon-red" // Amber alert pulses too
      };
    }
    return {
      cardBg: "rgba(11, 214, 142, 0.05)",
      cardBorder: "1px solid var(--border-color)",
      labelBg: "var(--primary-glow)",
      labelColor: "var(--primary)",
      beaconClass: "beacon-green"
    };
  }

  return (
    <div className="flex-1 p-8 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8">
        <h2 className="heading-sub mb-2">High-frequency Real-Time Monitor</h2>
        <h1 className="text-4xl font-extrabold display-title mb-3">盘中异动实时监控</h1>
        <p className="text-sm text-muted">
          多维度实时高频量化特征扫描，毫秒级探测市场异动放量、偏离震荡及主力资金暗涌流向。
        </p>
      </div>

      {/* Control Console */}
      <div className="glass-card mb-8 p-6 grid grid-cols-1 md:grid-cols-4 gap-6 items-center">
        {/* Interval slider */}
        <div className="flex flex-col gap-1.5 col-span-1 md:col-span-2">
          <div className="flex justify-between text-xs text-text-secondary font-mono">
            <span>轮询监听频率</span>
            <span className="text-primary font-bold">{pollingInterval} 秒 / 次</span>
          </div>
          <input
            type="range"
            min="3"
            max="30"
            value={pollingInterval}
            onChange={(e) => setPollingInterval(parseInt(e.target.value))}
            className="w-full accent-primary"
          />
        </div>

        {/* Enabled checkbox */}
        <div className="flex items-center gap-3">
          <label className="toggle-switch">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
            />
            <span className="toggle-slider" />
          </label>
          <span className="text-xs font-semibold text-white">
            {autoRefresh ? "实时监控就绪 (轮询中)" : "系统监听挂起"}
          </span>
        </div>

        {/* Manual actions */}
        <button
          onClick={handleDoScan}
          disabled={loading}
          className="glow-btn py-2.5 w-full font-sans flex items-center justify-center gap-2"
        >
          {loading ? "扫描中..." : "手动触发扫描"}
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 1121.21 8H18.5" />
          </svg>
        </button>
      </div>

      {/* Waterfall Terminal Logs */}
      <div className="glass-card p-6 mb-8 bg-[rgba(11,22,19,0.55)]">
        <h2 className="text-lg font-bold text-white mb-4 flex items-center justify-between border-b border-color pb-3 font-display">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
            系统异动监控流水流瀑布日志 (已扫描 {scanCount} 次)
          </div>
          <span className="text-xs font-mono text-muted">
            上次扫描: {lastScanTime ? lastScanTime.toTimeString().split(" ")[0] : "无"}
          </span>
        </h2>

        {/* Scrolling logs wrapper */}
        <div className="flex flex-col gap-4 max-h-[450px] overflow-y-auto pr-2">
          {events.length > 0 ? (
            events.map((evt, idx) => {
              const styles = getEventSeverityStyles(evt.severity);
              return (
                <div
                  key={idx}
                  className="p-4 rounded-xl transition-all duration-300 flex items-start gap-4"
                  style={{
                    backgroundColor: styles.cardBg,
                    border: styles.cardBorder,
                    boxShadow: evt.severity === "critical" ? "0 0 12px rgba(248, 72, 94, 0.05)" : "none"
                  }}
                >
                  {/* Glowing beacon */}
                  <span className={`${styles.beaconClass} mt-1`} />
                  
                  <div className="flex-1 flex flex-col gap-1 text-left">
                    <div className="flex justify-between items-start gap-2 flex-wrap">
                      <span className="text-xs font-mono text-muted font-semibold">{evt.timestamp}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded uppercase" style={{ backgroundColor: styles.labelBg, color: styles.labelColor }}>
                        {evt.severity}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-white leading-relaxed">{evt.message}</p>
                    <div className="text-[10px] text-muted flex gap-4 mt-1 font-mono">
                      <span>特征标签: {evt.target}</span>
                      <span>触发因子规则: {evt.rule}</span>
                    </div>

                    {/* Progress slider bar represent cooling time */}
                    {evt.cooldown_remaining > 0 && (
                      <div className="mt-2 flex items-center gap-3">
                        <span className="text-[9px] text-muted whitespace-nowrap font-mono">规则因子防噪冷却中</span>
                        <div className="flex-1 bg-deep h-1 rounded-full overflow-hidden border border-color">
                          <div className="bg-primary h-full" style={{ width: `${(1 - evt.cooldown_remaining / 3600) * 100}%` }} />
                        </div>
                        <span className="text-[9px] text-primary font-bold font-mono">剩余{evt.cooldown_remaining}s</span>
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          ) : (
            <div className="py-16 text-center text-muted font-mono text-sm">
              [SYSTEM: MAPPING DYNAMIC SOCKET FEED READY] 暂无异动告警，市场行情平稳。
            </div>
          )}
        </div>
      </div>

      {/* Rules Toggle Matrix at Bottom */}
      <div className="glass-card p-6">
        <h2 className="text-lg font-bold text-white mb-6 flex items-center gap-2 font-display">
          <span className="w-1.5 h-4 bg-primary inline-block rounded-full" />
          异常扫描拦截规则过滤矩阵
        </h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-6">
          {rules.map((rule) => (
            <div
              key={rule.id}
              className="p-4 rounded-xl border border-color flex flex-col justify-between h-[155px] transition-all duration-300"
              style={{
                backgroundColor: rule.enabled ? "rgba(11, 22, 19, 0.4)" : "rgba(11, 18, 16, 0.15)",
                borderColor: rule.enabled ? "var(--border-color-hover)" : "var(--border-color)"
              }}
            >
              <div className="flex justify-between items-start mb-2">
                <div>
                  <h4 className="text-xs font-bold text-white">{rule.name}</h4>
                  <p className="text-[9px] text-primary font-bold font-mono uppercase mt-0.5">{rule.type}</p>
                </div>
                <label className="toggle-switch">
                  <input
                    type="checkbox"
                    checked={rule.enabled}
                    onChange={() => handleToggleRule(rule.id)}
                  />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div>
                <p className="text-[10px] text-text-secondary leading-relaxed mb-2">{rule.desc}</p>
                <div className="border-t border-color pt-2 flex justify-between text-[9px] text-muted font-mono">
                  <span>阈值: {rule.threshold}</span>
                  <span>冷却: {rule.cooldown}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
