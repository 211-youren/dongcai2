import React, { useState, useEffect } from "react";
import { api } from "../api";

export default function Sidebar({ currentPage, setCurrentPage }) {
  const [health, setHealth] = useState({ loading: true, online: false, db: "Offline" });

  useEffect(() => {
    async function checkHealth() {
      try {
        const res = await api.fetchSystemHealth();
        if (res && (res.status === "healthy" || res.status === "success" || res.status === "degraded")) {
          const dbStatus = res.services?.database || "unknown";
          setHealth({
            loading: false,
            online: true,
            db: "东财官方 API"
          });
        } else {
          setHealth({ loading: false, online: false, db: "Offline" });
        }
      } catch (e) {
        setHealth({ loading: false, online: false, db: "Offline" });
      }
    }
    
    checkHealth();
    const timer = setInterval(checkHealth, 15000); // 15秒静默刷新
    return () => clearInterval(timer);
  }, []);

  const menuItems = [
    {
      id: "Overview",
      label: "系统概览",
      icon: (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 6a2 2 0 012-2h2a2 2 0 012 2v4a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v4a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v4a2 2 0 01-2 2H6a2 2 0 01-2-2v-4zM14 16a2 2 0 012-2h2a2 2 0 012 2v4a2 2 0 01-2 2h-2a2 2 0 01-2-2v-4z" />
        </svg>
      )
    },
    {
      id: "Diagnosis",
      label: "个股全景诊断",
      icon: (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
      )
    },
    {
      id: "Backtest",
      label: "策略回测沙盒",
      icon: (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" />
        </svg>
      )
    },
    {
      id: "PaperTrading",
      label: "极速模拟盘",
      icon: (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      )
    },
    {
      id: "Pricing",
      label: "SaaS 订阅中心",
      icon: (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" />
        </svg>
      )
    }
  ];

  return (
    <div className="w-72 flex flex-col justify-between shrink-0 h-screen p-4 bg-transparent relative z-10">
      <div className="flex-1 flex flex-col glass-card border-card-border p-0 overflow-hidden shadow-[0_0_30px_rgba(0,0,0,0.8)] rounded-3xl">
        {/* LOGO Header */}
        <div className="flex items-center px-6 py-8 border-b border-card-border gap-4 bg-gradient-to-b from-[#1a2030] to-transparent">
          <div className="flex flex-col">
            <h1 className="text-lg font-bold tracking-widest text-slate-100 m-0 p-0 text-left" style={{ textShadow: "0 0 10px rgba(255,255,255,0.2)" }}>
              东财智能投研
            </h1>
            <p className="text-[10px] text-primary/70 text-left font-mono tracking-widest mt-1">QUANT TERMINAL Pro</p>
          </div>
        </div>

        {/* Navigation Menu */}
        <nav className="flex flex-col gap-2 p-4 mt-2 flex-1 overflow-y-auto overflow-x-hidden">
          {menuItems.map((item) => {
            const isActive = currentPage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setCurrentPage(item.id)}
                className={`group relative flex items-center gap-3 px-4 py-3.5 rounded-xl text-sm font-semibold transition-all duration-300 border text-left overflow-hidden ${
                  isActive 
                    ? "bg-[#3b82f6]/10 border-[#3b82f6]/40 text-[#3b82f6] shadow-[inset_0_0_20px_rgba(59,130,246,0.05)]" 
                    : "bg-transparent border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                {/* Active Indicator Line */}
                {isActive && <div className="absolute left-0 top-0 bottom-0 w-1 bg-[#3b82f6] shadow-[0_0_10px_#3b82f6]" />}
                
                <span className={`transition-colors duration-300 ${isActive ? "text-[#3b82f6]" : "text-slate-500 group-hover:text-slate-300"}`}>
                  {item.icon}
                </span>
                <span className="flex-1 tracking-wide">{item.label}</span>
                {isActive && <span className="w-1.5 h-1.5 rounded-full bg-[#3b82f6] shadow-[0_0_8px_#3b82f6] animate-pulse" />}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Health Panel (Floating) */}
      <div className="mt-4 glass-card border-card-border p-5 flex flex-col gap-3 shadow-[0_0_20px_rgba(0,0,0,0.5)] rounded-2xl flex-shrink-0">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-500 font-medium tracking-wider">后端引擎状态</span>
          <div className="flex items-center gap-2">
            <span className={`font-mono font-bold ${health.online ? "text-[#3b82f6]" : "text-slate-400"}`}>
              {health.online ? "在线" : "离线"}
            </span>
            <span className={`w-2 h-2 rounded-full ${health.online ? "bg-[#3b82f6] shadow-[0_0_8px_#3b82f6] animate-pulse" : "bg-red-500 shadow-[0_0_8px_red] animate-pulse"}`} />
          </div>
        </div>

        <div className="flex items-center justify-between text-xs mt-1">
          <span className="text-slate-500 font-medium tracking-wider">行情数据源</span>
          <span className="text-slate-300 font-bold font-mono text-[10px] bg-white/5 px-2 py-1 rounded">
            {health.db === "Offline" ? "离线" : health.db.toUpperCase()}
          </span>
        </div>

        <div className="mt-3 pt-3 border-t border-card-border flex flex-col gap-1 text-[9px] text-slate-600 font-mono leading-relaxed">
          <span>{">"} 系统架构: 全真投研极客版</span>
          <span>{">"} 交易引擎: 东方财富 QUANT</span>
          <span>{">"} 当前版本: 3.0.0-rc (Pro)</span>
        </div>
      </div>
    </div>
  );
}
