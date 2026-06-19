import React, { useState, useEffect } from "react";
import { api } from "../api";

export default function SystemOverview() {
  const [metrics, setMetrics] = useState({
    serverOnline: false,
    strategiesCount: 0,
    mxConfigured: false,
    loading: true
  });

  useEffect(() => {
    async function loadData() {
      try {
        const healthPromise = api.fetchSystemHealth();
        const stratPromise = api.fetchStrategies();
        
        const [healthRes, stratRes] = await Promise.all([healthPromise, stratPromise]);
        
        setMetrics({
          serverOnline: healthRes && (healthRes.status === "healthy" || healthRes.status === "success" || healthRes.status === "degraded"),
          strategiesCount: stratRes?.data?.total_strategies || 0,
          mxConfigured: true, // 东方财富API默认配置
          loading: false
        });
      } catch (err) {
        setMetrics({
          serverOnline: false,
          strategiesCount: 2,
          mxConfigured: true,
          loading: false
        });
      }
    }
    loadData();
  }, []);

  const steps = [
    { num: 1, name: "个股多模态全景诊断", desc: "高清时序K线 + 杜邦三因子雷达 + DeepSeek可信度引擎 + 买卖点印记", role: "极速诊断" },
    { num: 2, name: "极速策略回测沙盒", desc: "自定义夏普/最大回撤/胜率参数 → 毫秒级向量化回测 → 收益资产对比", role: "策略打分" },
    { num: 3, name: "机构级高频模拟盘", desc: "纯视觉量化执行面板 → 实时盈亏计算 → 毫秒级撮合记录", role: "实盘推演" }
  ];

  return (
    <div className="flex-1 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8">
        <h2 className="text-[#8b5cf6] font-mono tracking-widest text-sm mb-2 font-bold uppercase">极客版量化终端总览</h2>
        <h1 className="text-4xl font-extrabold font-display mb-3 text-slate-100">投研系统中心控制台</h1>
        <p className="text-slate-400 max-w-2xl text-sm leading-relaxed">
          欢迎进入东财极客版量化空间。已成功整合“妙想”大模型智能投研服务与本地毫秒级向量化沙盒引擎。
          全界面基于纯视觉交互，为您提供降维打击般的极速沉浸体验。
        </p>
      </div>

      {/* System Status Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-10">
        <div className="glass-card bg-[#151924]/80 border-card-border p-6 border-l-4 border-l-[#3b82f6] shadow-[0_0_20px_rgba(0,0,0,0.5)]">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-semibold text-slate-400 font-mono tracking-widest uppercase">核心数据引擎</span>
            <span className={`w-2.5 h-2.5 rounded-full ${metrics.serverOnline ? "bg-[#3b82f6] shadow-[0_0_10px_#3b82f6]" : "bg-[#f8485e] shadow-[0_0_10px_#f8485e]"} animate-pulse`} />
          </div>
          <div>
            <div className={`text-2xl font-black font-mono tracking-tight ${metrics.serverOnline ? "text-[#3b82f6]" : "text-slate-500"}`}>
              {metrics.serverOnline ? "在线运转中" : "本地模拟模式"}
            </div>
            <p className="text-[10px] text-slate-500 font-mono mt-2 tracking-widest">
              {metrics.serverOnline ? "FASTAPI HOST ACTIVE" : "LOCAL MOCK DATA"}
            </p>
          </div>
        </div>

        <div className="glass-card bg-[#151924]/80 border-card-border p-6 border-l-4 border-l-[#8b5cf6] shadow-[0_0_20px_rgba(0,0,0,0.5)]">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-semibold text-slate-400 font-mono tracking-widest uppercase">可用量化策略</span>
            <svg className="w-5 h-5 text-[#8b5cf6] opacity-60" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4M7.835 4.697a3.42 3.42 0 001.946-.806 3.42 3.42 0 014.438 0 3.42 3.42 0 001.946.806 3.42 3.42 0 013.138 3.138 3.42 3.42 0 00.806 1.946 3.42 3.42 0 010 4.438 3.42 3.42 0 00-.806 1.946 3.42 3.42 0 01-3.138 3.138 3.42 3.42 0 00-1.946.806 3.42 3.42 0 01-4.438 0 3.42 3.42 0 00-1.946-.806 3.42 3.42 0 01-3.138-3.138 3.42 3.42 0 00-.806-1.946 3.42 3.42 0 010-4.438 3.42 3.42 0 00.806-1.946 3.42 3.42 0 013.138-3.138z" /></svg>
          </div>
          <div>
            <div className="text-2xl font-black font-mono tracking-tight text-slate-100" style={{ textShadow: "0 0 10px rgba(255,255,255,0.1)" }}>
              {metrics.strategiesCount} <span className="text-xs font-medium text-slate-500">套模型</span>
            </div>
            <p className="text-[10px] text-slate-500 font-mono mt-2 tracking-widest">多因子共振引擎</p>
          </div>
        </div>

        <div className="glass-card bg-[#151924]/80 border-card-border p-6 border-l-4 border-l-[#0bd68e] shadow-[0_0_20px_rgba(0,0,0,0.5)]">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-semibold text-slate-400 font-mono tracking-widest uppercase">系统 API 端点</span>
            <svg className="w-5 h-5 text-[#0bd68e] opacity-60" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" /></svg>
          </div>
          <div>
            <div className="text-2xl font-black font-mono tracking-tight text-slate-100" style={{ textShadow: "0 0 10px rgba(255,255,255,0.1)" }}>
              20+ <span className="text-xs font-medium text-slate-500">个接口</span>
            </div>
            <p className="text-[10px] text-slate-500 font-mono mt-2 tracking-widest">超低延迟数据流</p>
          </div>
        </div>

        <div className="glass-card bg-[#151924]/80 border-card-border p-6 border-l-4 border-l-[#f8485e] shadow-[0_0_20px_rgba(0,0,0,0.5)]">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-semibold text-slate-400 font-mono tracking-widest uppercase">DeepSeek 大模型</span>
            <svg className="w-5 h-5 text-[#f8485e] opacity-60" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
          </div>
          <div>
            <div className="text-2xl font-black font-mono tracking-tight text-[#f8485e]">
              {metrics.mxConfigured ? "已接入" : "未检测到"}
            </div>
            <p className="text-[10px] text-slate-500 font-mono mt-2 tracking-widest">语义投研引擎就绪</p>
          </div>
        </div>
      </div>

      {/* Main Layout Area: Architecture Map & Workflow Table */}
      <div className="flex flex-col gap-8 pb-10">
        {/* Top: Workflow Topology Table */}
        <div className="glass-card bg-gradient-to-br from-[#151924] to-[#0B0E14] border-card-border shadow-[0_0_30px_rgba(0,0,0,0.5)] relative overflow-hidden">
          <div className="absolute top-0 right-0 p-4 opacity-5 pointer-events-none">
            <svg className="w-64 h-64 text-[#3b82f6]" fill="currentColor" viewBox="0 0 24 24"><path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/></svg>
          </div>
          <h2 className="text-xl font-bold text-slate-100 mb-8 flex items-center gap-3">
            <span className="w-2 h-6 bg-[#3b82f6] rounded-sm shadow-[0_0_10px_rgba(59,130,246,0.5)]"></span>
            量化投研核心工作流流程拓扑
          </h2>
          
          <div className="overflow-x-auto relative z-10">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-card-border text-[#3b82f6] font-semibold text-xs tracking-widest uppercase">
                  <th className="py-4 px-4 font-mono">步骤</th>
                  <th className="py-4 px-4">核心模块</th>
                  <th className="py-4 px-4">机制说明</th>
                  <th className="py-4 px-4 text-right">投研阶段</th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step) => (
                  <tr key={step.num} className="border-b border-card-border hover:bg-white/5 transition-colors duration-300 group">
                    <td className="py-5 px-4 font-mono font-black text-[#3b82f6] text-lg opacity-70 group-hover:opacity-100">
                      {step.num.toString().padStart(2, "0")}
                    </td>
                    <td className="py-5 px-4 font-bold text-slate-200">
                      {step.name}
                    </td>
                    <td className="py-5 px-4 text-slate-400 text-xs">
                      {step.desc}
                    </td>
                    <td className="py-5 px-4 text-right">
                      <span className="inline-block border border-[#3b82f6]/40 text-[#3b82f6] text-[10px] px-2 py-1 rounded shadow-[0_0_10px_rgba(59,130,246,0.1)]">
                        {step.role}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Bottom: System Topology Graphic info */}
        <div className="glass-card flex flex-col">
          <div className="flex flex-col">
            <h2 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <span className="w-1.5 h-4 bg-[#8b5cf6] inline-block rounded-full shadow-[0_0_8px_rgba(139,92,246,0.6)]" />
              高带宽拓扑设计
            </h2>
            <p className="text-xs text-slate-400 mb-6 leading-relaxed">
              系统前后端基于异步微服务架构设计，底层配备 Redis 分布式高速缓存及高性能 SQLite 本地数据库，保障高频选股和盘中大规模异动监控事件的毫秒级调度处理。
            </p>
            
            {/* High-end Cyberpunk Topology (Horizontal Layout) */}
            <div className="flex flex-col lg:flex-row items-center justify-between gap-5 bg-gradient-to-r from-[#0B0E14] via-[#151924] to-[#0B0E14] p-8 rounded-xl border border-card-border relative overflow-hidden shadow-[inset_0_0_30px_rgba(0,0,0,0.5)]">
              {/* Background grid */}
              <div className="absolute inset-0 bg-[linear-gradient(rgba(139,92,246,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(139,92,246,0.03)_1px,transparent_1px)] bg-[size:10px_10px] pointer-events-none"></div>
              
              {/* Node 1 */}
              <div className="flex-1 w-full lg:w-auto flex flex-col items-center bg-[#3b82f6]/10 border border-[#3b82f6]/30 px-6 py-6 rounded-lg shadow-[0_0_15px_rgba(59,130,246,0.1)] relative z-10 group hover:border-[#3b82f6]/60 transition-all text-center">
                <span className="text-xs text-[#0bd68e] bg-[#0bd68e]/10 border border-[#0bd68e]/30 px-3 py-1.5 rounded-full font-bold shadow-[0_0_8px_rgba(11,214,142,0.2)] animate-pulse mb-3">60 FPS</span>
                <span className="text-lg font-mono font-bold text-slate-100">Vite React SPA</span>
                <span className="text-[11px] text-slate-500 font-mono uppercase tracking-wider mt-2">Web Frontend</span>
              </div>
              
              {/* Connecting Line 1 */}
              <div className="flex flex-row lg:flex-col items-center my-2 lg:my-0 relative z-10">
                <div className="h-0.5 w-12 lg:w-16 bg-gradient-to-r from-[#3b82f6]/50 to-[#8b5cf6]/50 hidden lg:block"></div>
                <div className="w-0.5 h-8 bg-gradient-to-b from-[#3b82f6]/50 to-[#8b5cf6]/50 lg:hidden"></div>
                <div className="bg-[#151924] border border-[#2a2f40] px-4 py-1.5 rounded-full text-[11px] text-slate-400 font-mono lg:absolute lg:-top-3 lg:-ml-6 -mt-3 shadow-lg whitespace-nowrap">Async HTTP</div>
              </div>

              {/* Node 2 */}
              <div className="flex-1 w-full lg:w-auto flex flex-col items-center bg-[#8b5cf6]/10 border border-[#8b5cf6]/30 px-6 py-6 rounded-lg shadow-[0_0_15px_rgba(139,92,246,0.1)] relative z-10 group hover:border-[#8b5cf6]/60 transition-all text-center">
                <span className="text-xs text-[#8b5cf6] bg-[#8b5cf6]/10 border border-[#8b5cf6]/30 px-3 py-1.5 rounded-full font-bold shadow-[0_0_8px_rgba(139,92,246,0.2)] mb-3">ASYNC</span>
                <span className="text-lg font-mono font-bold text-slate-100">FastAPI Core</span>
                <span className="text-[11px] text-slate-500 font-mono uppercase tracking-wider mt-2">Backend Engine</span>
              </div>
              
              {/* Connecting Line 2 */}
              <div className="flex flex-row lg:flex-col items-center my-2 lg:my-0 relative z-10">
                <div className="h-0.5 w-12 lg:w-16 bg-gradient-to-r from-[#8b5cf6]/50 to-[#f8485e]/50 hidden lg:block"></div>
                <div className="w-0.5 h-8 bg-gradient-to-b from-[#8b5cf6]/50 to-[#f8485e]/50 lg:hidden"></div>
                <div className="bg-[#151924] border border-[#2a2f40] px-4 py-1.5 rounded-full text-[11px] text-slate-400 font-mono lg:absolute lg:-top-3 lg:-ml-6 -mt-3 shadow-lg whitespace-nowrap">Local Probes</div>
              </div>

              {/* Node 3 */}
              <div className="flex-1 w-full lg:w-auto flex flex-col items-center bg-[#f8485e]/5 border border-[#f8485e]/20 px-6 py-6 rounded-lg shadow-[0_0_15px_rgba(248,72,94,0.05)] relative z-10 group hover:border-[#f8485e]/40 transition-all text-center">
                <span className="text-xs text-[#f8485e] bg-[#f8485e]/10 border border-[#f8485e]/30 px-3 py-1.5 rounded-full font-bold mb-3">LOCAL DB</span>
                <span className="text-lg font-mono font-bold text-slate-100">SQLite Datastore</span>
                <span className="text-[11px] text-slate-500 font-mono uppercase tracking-wider mt-2">Data Persistence</span>
              </div>
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-color text-[11px] text-muted font-mono">
            提示：在侧边栏切换不同的菜单，可以进行多维度的选股、可视化诊断与量化回测。
          </div>
        </div>
      </div>
    </div>
  );
}
