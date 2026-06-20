import React, { useState } from "react";

export default function PricingDashboard() {
  const [activeTab, setActiveTab] = useState("subscription"); // subscription or token_refills
  const [purchaseStatus, setPurchaseStatus] = useState({ show: false, plan: "", msg: "" });
  const [refillCalc, setRefillCalc] = useState({ runs: 10, reviews: 20 });

  const plans = [
    {
      name: "免费标准版",
      price: "￥0",
      period: "永久免费",
      color: "border-l-slate-500",
      textColor: "text-slate-400",
      btnText: "当前版本",
      active: true,
      features: [
        "查看基础 K 线与技术指标回测",
        "个股多模态 AI 诊断限制 5 次/日",
        "极速模拟账户基础挂单建仓",
        "公用大模型通道 (低优先级排队)"
      ]
    },
    {
      name: "极客专业版",
      price: "￥99",
      period: "每月 / ￥799 每年 (节省 33%)",
      color: "border-l-[#3b82f6] border-t-[#3b82f6]/20",
      textColor: "text-[#3b82f6]",
      btnText: "立即升级",
      active: false,
      badge: "最受欢迎",
      features: [
        "解锁 AI 智能多维参数网格寻优",
        "RSRS 阻力支撑与情绪动量共振因子",
        "个股多模态 AI 诊断扩展至 100 次/日",
        "独占 Redis 高速缓存通道 (O(1) 响应)",
        "自动生成盘后 subjective 交易复盘日志"
      ]
    },
    {
      name: "机构企业版",
      price: "￥1,999",
      period: "每月 / ￥16,800 每年",
      color: "border-l-[#8b5cf6] border-t-[#8b5cf6]/20",
      textColor: "text-[#8b5cf6]",
      btnText: "联系商务部署",
      active: false,
      badge: "超低延迟",
      features: [
        "解除所有多核网格并行寻优并发限制",
        "自定义多智能体共鸣决策链权重",
        "挂载早盘 9:15 异常舆情风控平仓接口",
        "大模型并发 Semaphore 5 线程池独享",
        "全量自选股池离线定时打标 ETL DAGs"
      ]
    }
  ];

  const refills = [
    { name: "微量体验包", tokens: "5,000 点", price: "￥9.9", desc: "适合日常体验，折合约 33 次 AI 诊断。" },
    { name: "标准算力包", tokens: "10,000 点", price: "￥19.9", desc: "性价比推荐，折合约 66 次 AI 流式诊断。", badge: "最超值" },
    { name: "超级充能包", tokens: "50,000 点", price: "￥79.9", desc: "重度交易极客首选，支持 330 次以上 AI 深度会审。" }
  ];

  function handleSubscribe(planName) {
    if (planName === "免费标准版") return;
    setPurchaseStatus({
      show: true,
      plan: planName,
      msg: `系统已模拟生成 ${planName} 的支付宝/微信支付二维码，在真实部署中将回调支付网关并解锁功能权限。`
    });
  }

  function handleBuyRefill(packageName, price) {
    setPurchaseStatus({
      show: true,
      plan: packageName,
      msg: `您正在模拟购买 [${packageName}] (${price})。支付成功后，算力点数将自动存入您的本地 Redis 账户中，供 Agent 实时扣减。`
    });
  }

  // Calculate tokens needed
  const totalTokensNeeded = (refillCalc.runs * 150) + (refillCalc.reviews * 50);

  return (
    <div className="flex-1 text-left overflow-y-auto" style={{ maxHeight: "100vh" }}>
      {/* Page Header */}
      <div className="mb-8 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-[#3b82f6] font-mono tracking-widest text-sm mb-2 font-bold uppercase">SaaS 商业化订阅中心</h2>
          <h1 className="text-4xl font-extrabold font-display mb-3 text-slate-100">东财智能量化增值服务</h1>
          <p className="text-slate-400 max-w-2xl text-sm leading-relaxed">
            极速策略寻优与多智能体流式会审功能已正式商用。订阅专业版或购买算力积分包即可激活全部核心模块。
          </p>
        </div>
        
        {/* Navigation Tabs */}
        <div className="flex bg-[#0B0E14] border border-color/40 p-1.5 rounded-xl self-start md:self-center">
          <button
            onClick={() => setActiveTab("subscription")}
            className={`px-5 py-2 rounded-lg text-xs font-bold transition-all ${
              activeTab === "subscription"
                ? "bg-[#3b82f6] text-white shadow-lg"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            SaaS 会员订阅
          </button>
          <button
            onClick={() => setActiveTab("refills")}
            className={`px-5 py-2 rounded-lg text-xs font-bold transition-all ${
              activeTab === "refills"
                ? "bg-[#3b82f6] text-white shadow-lg"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            算力积分充值
          </button>
        </div>
      </div>

      {/* Simulated Payment Gateway Modal */}
      {purchaseStatus.show && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="glass-card bg-[#151924] border-card-border p-6 max-w-md w-full text-center relative shadow-[0_0_50px_rgba(0,0,0,0.8)] border border-white/10 rounded-2xl">
            <button
              onClick={() => setPurchaseStatus({ show: false, plan: "", msg: "" })}
              className="absolute top-4 right-4 text-slate-500 hover:text-white transition-colors"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" /></svg>
            </button>
            <div className="w-16 h-16 bg-[#3b82f6]/10 border border-[#3b82f6]/30 text-[#3b82f6] rounded-full flex items-center justify-center mx-auto mb-4 animate-bounce">
              <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" /></svg>
            </div>
            <h3 className="text-lg font-bold text-white mb-2">订单确认 - {purchaseStatus.plan}</h3>
            <p className="text-xs text-slate-400 leading-relaxed mb-6">
              {purchaseStatus.msg}
            </p>
            
            {/* Visual Simulated Mock Qrcode */}
            <div className="w-40 h-40 bg-white border border-slate-700 p-2.5 mx-auto mb-6 flex flex-col items-center justify-center rounded-lg shadow-inner">
              <div className="grid grid-cols-5 gap-1.5 w-full h-full opacity-80">
                {Array.from({ length: 25 }).map((_, i) => (
                  <div key={i} className={`rounded-sm ${(i * 7 + 13) % 3 === 0 || i % 6 === 0 ? "bg-slate-900" : "bg-transparent"}`} />
                ))}
              </div>
            </div>

            <button
              onClick={() => setPurchaseStatus({ show: false, plan: "", msg: "" })}
              className="w-full py-3 bg-[#3b82f6] hover:bg-[#3b82f6]/80 text-white rounded-xl text-xs font-bold font-mono transition-all uppercase tracking-wider"
            >
              模拟支付成功 (回调激活)
            </button>
          </div>
        </div>
      )}

      {activeTab === "subscription" ? (
        /* Subscriptions Section */
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 pb-10">
          {plans.map((plan, idx) => (
            <div
              key={idx}
              className={`glass-card bg-gradient-to-br from-[#151924]/90 to-[#0B0E14]/90 border-card-border p-6 flex flex-col justify-between shadow-[0_0_30px_rgba(0,0,0,0.5)] border-l-4 ${plan.color} relative overflow-hidden transition-all duration-300 hover:scale-[1.03] hover:shadow-[0_0_30px_rgba(59,130,246,0.15)]`}
            >
              {plan.badge && (
                <div className="absolute top-3 right-3 bg-[#3b82f6] text-white text-[9px] font-black uppercase px-2 py-0.5 rounded tracking-widest">
                  {plan.badge}
                </div>
              )}
              
              <div>
                <h2 className="text-xl font-bold text-white mb-2">{plan.name}</h2>
                <div className="flex items-baseline gap-1.5 mb-1 mt-4">
                  <span className="text-3xl font-black font-mono text-white">{plan.price}</span>
                  <span className="text-xs text-slate-500 font-mono">/ 月</span>
                </div>
                <p className="text-[10px] text-slate-500 font-mono mb-6">{plan.period}</p>
                
                <div className="border-t border-color/40 pt-5 mt-4">
                  <ul className="flex flex-col gap-3 text-xs text-slate-400">
                    {plan.features.map((feat, fidx) => (
                      <li key={fidx} className="flex items-start gap-2.5 leading-relaxed">
                        <svg className={`w-4 h-4 shrink-0 ${plan.textColor}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5" d="M5 13l4 4L19 7" />
                        </svg>
                        <span>{feat}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="mt-8 pt-4">
                <button
                  onClick={() => handleSubscribe(plan.name)}
                  disabled={plan.active}
                  className={`w-full py-3 rounded-xl text-xs font-bold font-mono tracking-widest transition-all ${
                    plan.active
                      ? "bg-[#1f293d]/50 text-slate-500 cursor-not-allowed border border-color/20"
                      : "bg-[#3b82f6] text-white hover:bg-[#3b82f6]/80 shadow-[0_0_15px_rgba(59,130,246,0.3)]"
                  }`}
                >
                  {plan.btnText}
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        /* Token Refills Section */
        <div className="flex flex-col gap-8 pb-10">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {refills.map((pkg, idx) => (
              <div
                key={idx}
                className="glass-card bg-gradient-to-br from-[#151924]/80 to-[#0B0E14]/80 border-card-border p-6 flex flex-col justify-between shadow-[0_0_20px_rgba(0,0,0,0.5)] border border-color/30 relative hover:border-[#3b82f6]/40 transition-all duration-300"
              >
                {pkg.badge && (
                  <div className="absolute top-3 right-3 bg-amber-500 text-white text-[9px] font-black uppercase px-2 py-0.5 rounded tracking-widest">
                    {pkg.badge}
                  </div>
                )}
                
                <div>
                  <h3 className="text-sm font-semibold text-slate-400 font-mono tracking-widest uppercase">{pkg.name}</h3>
                  <div className="text-2xl font-black text-white font-mono mt-3 mb-1">
                    {pkg.tokens}
                  </div>
                  <div className="text-[#3b82f6] text-sm font-bold font-mono mb-4">{pkg.price}</div>
                  <p className="text-xs text-slate-500 leading-relaxed pt-3 border-t border-color/40">{pkg.desc}</p>
                </div>

                <button
                  onClick={() => handleBuyRefill(pkg.name, pkg.price)}
                  className="w-full mt-6 py-2.5 bg-[#0B0E14] border border-[#3b82f6]/30 hover:border-[#3b82f6] text-[#3b82f6] hover:bg-[#3b82f6]/10 rounded-xl text-xs font-bold font-mono transition-all tracking-wider"
                >
                  立即购买
                </button>
              </div>
            ))}
          </div>

          {/* Interactive Token Usage Estimator */}
          <div className="glass-card p-6 bg-[#151924]/50 border-color/40">
            <h2 className="text-sm font-bold text-white mb-4 uppercase tracking-wider flex items-center gap-2">
              <span className="w-1.5 h-4 bg-[#8b5cf6] inline-block rounded-full shadow-[0_0_8px_rgba(139,92,246,0.6)]" />
              算力点数消耗估算器
            </h2>
            <p className="text-xs text-slate-500 mb-6 leading-relaxed">
              输入您的预期使用量，系统将自动计算您每天在后台调用 Agent 所需的总算力点数。（提示：单次流式多 Agent 全景诊断扣除 150 点，单次盘后 subjective 交易复盘日志扣除 50 点）。
            </p>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-8 items-center">
              <div className="flex flex-col gap-6">
                <div className="flex flex-col gap-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>个股全景诊断次数 (天)</span>
                    <span className="font-mono text-white font-bold">{refillCalc.runs} 次</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="100"
                    value={refillCalc.runs}
                    onChange={(e) => setRefillCalc(prev => ({ ...prev, runs: parseInt(e.target.value) }))}
                    className="w-full accent-[#3b82f6] bg-[#0B0E14] h-1.5 rounded-lg appearance-none cursor-pointer"
                  />
                </div>

                <div className="flex flex-col gap-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>交易复盘日志生成次数 (天)</span>
                    <span className="font-mono text-white font-bold">{refillCalc.reviews} 次</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="100"
                    value={refillCalc.reviews}
                    onChange={(e) => setRefillCalc(prev => ({ ...prev, reviews: parseInt(e.target.value) }))}
                    className="w-full accent-[#3b82f6] bg-[#0B0E14] h-1.5 rounded-lg appearance-none cursor-pointer"
                  />
                </div>
              </div>

              <div className="bg-[#0B0E14]/60 border border-color/40 rounded-xl p-6 text-center md:max-w-xs md:mx-auto w-full">
                <span className="text-[10px] text-slate-500 font-mono tracking-widest uppercase">单日算力消耗估算</span>
                <div className="text-3xl font-black text-[#8b5cf6] font-mono mt-2 mb-1 shadow-glow" style={{ textShadow: "0 0 15px rgba(139,92,246,0.3)" }}>
                  {totalTokensNeeded.toLocaleString()} 点
                </div>
                <p className="text-[10px] text-slate-500 font-mono mt-3 leading-relaxed">
                  相当于每天消耗标准包的 {(totalTokensNeeded / 10000).toFixed(1)} 倍算力。
                </p>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
