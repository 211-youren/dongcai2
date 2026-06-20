import logging
import json
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from services.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class DecisionResponse(BaseModel):
    """会审决策委员会输出的结构化 JSON 规范"""
    final_action: str = Field(..., description="最终投资建议: BUY, SELL, HOLD")
    confidence: float = Field(..., description="投资建议置信度 (0.0 到 1.0)")
    report_markdown: str = Field(..., description="Markdown 格式的全景投资建议分析长文报告")
    technical_report: str = Field(..., description="技术面专家诊断部分")
    fundamental_report: str = Field(..., description="基本面专家诊断部分")
    sentiment_report: str = Field(..., description="情绪面专家诊断部分")
    triggered_skills: List[Dict[str, Any]] = Field(..., description="触发的策略详情列表")


class DecisionAgent(BaseAgent):
    """决策委员会主审智能体 - 负责整合多智能体意见、会审表决、并执行数理强拦截风控"""

    def __init__(self, mode: str = "online"):
        system_prompt = (
            "你是一个常驻的量化主审与风控决策智能体 (DecisionAgent)，担任投资决策委员会主席角色。"
            "你负责汇总技术面智能体、基本面智能体、舆情情绪智能体提供的诊断结论，以及策略匹配规则结果。"
            "你需要进行综合研判，给出一个明确的最终交易决策（BUY / SELL / HOLD）及置信度评分。"
            "你需要编写一份高度专业、有说服力的 Markdown 全景诊断报告。报告结构应清晰包含：1. 核心投资决策建议 2. 技术形态综合会审 3. 财务基本面会审 4. 股吧舆情情绪会审 5. 综合风险因子排查。"
            "你必须严格遵循 JSON 格式输出，不得夹带任何 Markdown ``` 包装以外 of 闲聊文字。"
            "JSON 的字段名必须与以下规范一致：\n"
            "{\n"
            "  \"final_action\": \"BUY/SELL/HOLD\",\n"
            "  \"confidence\": 0.0 到 1.0 之间的浮点数,\n"
            "  \"report_markdown\": \"完整的分析诊断大文章\",\n"
            "  \"technical_report\": \"技术面诊断概要\",\n"
            "  \"fundamental_report\": \"基本面诊断概要\",\n"
            "  \"sentiment_report\": \"情绪面诊断概要\",\n"
            "  \"triggered_skills\": [策略列表]\n"
            "}"
        )
        super().__init__(role="DecisionAgent", system_prompt=system_prompt, mode=mode)


    def _apply_mathematical_guardrails(
        self,
        final_action: str,
        confidence: float,
        report_markdown: str,
        pack: Dict[str, Any]
    ) -> tuple[str, float, str]:
        """数理风控拦截闸门 (Anti-Hallucination hard-coded guardrails)"""
        override_triggered = False
        reasons = []

        # 1. 读取 RSRS
        rsrs_data = pack.get("rsrs_data", {})
        rsrs_score = rsrs_data.get("rsrs_score", 0.0)
        
        # 2. 读取技术面均线和K线最新价
        tech_data = pack.get("technical", {})
        indicators = tech_data.get("indicators", {})
        ma_values = tech_data.get("ma_values", {})
        klines = pack.get("kline_data", [])
        latest_close = None
        if klines:
            latest_close = klines[-1].get("close_price") or klines[-1].get("close")

        # 3. 读取财务杠杆与利润
        fund_data = pack.get("fundamental", {})
        margin = fund_data.get("NetProfitMargin") or fund_data.get("net_profit_margin")
        multiplier = fund_data.get("EquityMultiplier") or fund_data.get("equity_multiplier")

        # 4. 读取股吧帖子一票否决关键词
        guba_posts = pack.get("guba_posts", [])
        post_titles = " ".join([p.get("title", "") for p in guba_posts]).lower()

        # ====== 拦截规则开始 ======
        
        # 规则 1: RSRS 极端下行拦截
        if rsrs_score < -2.0 and final_action == "BUY":
            override_triggered = True
            reasons.append(f"RSRS 阻力支撑评分处于极弱下行区间 ({rsrs_score:.2f} < -2.0)，趋势强力向下破位。")

        # 规则 2: 技术均线空头排列拦截
        ma5 = ma_values.get("MA5")
        ma10 = ma_values.get("MA10")
        ma20 = ma_values.get("MA20")
        ma60 = ma_values.get("MA60")
        if ma5 and ma10 and ma20 and ma60:
            try:
                if float(ma5) < float(ma20) and float(ma10) < float(ma20) and float(ma20) < float(ma60) and final_action == "BUY":
                    override_triggered = True
                    reasons.append("个股均线呈典型中期空头排列 (MA5 < MA20 < MA60)，处于稳定下行通道中。")
            except Exception:
                pass

        # 规则 3: 偏离 20 日均线泡沫过大拦截
        if latest_close and ma20:
            try:
                if float(latest_close) > float(ma20) * 1.25 and final_action == "BUY":
                    override_triggered = True
                    reasons.append(f"个股收盘价 ({latest_close}) 偏离 MA20 ({ma20}) 超过 25%，处于情绪狂热泡沫顶峰。")
            except Exception:
                pass

        # 规则 4: 财务重特大危机拦截（例如公司亏损且杠杆乘数大于 5 倍）
        try:
            mult_val = float(str(multiplier).replace(",", "").replace("%", "").strip()) if multiplier else 1.0
            if mult_val > 5.0 and final_action == "BUY":
                override_triggered = True
                reasons.append(f"权益乘数财务杠杆过高 ({mult_val:.2f} 倍 > 5倍)，存在重大的债务及杠杆违约风险。")
        except Exception:
            pass

        # 规则 5: 股吧黑天鹅一票否决
        danger_terms = ["立案", "调查", "索赔", "造假", "恶意维权", "暴雷", "爆雷", "退市"]
        for term in danger_terms:
            if term in post_titles and final_action == "BUY":
                override_triggered = True
                reasons.append(f"股吧舆情发帖标题中存在一票否决高危风控词: '{term}'，涉嫌违法/爆雷传闻。")
                break

        # ====== 执行覆写覆写逻辑 ======
        if override_triggered:
            original_action = final_action
            # 强行将决策篡改为 HOLD
            new_action = "HOLD"
            # 信心微调为 0.99 强制执行
            new_confidence = 0.99
            
            logger.warning(f"Mathematical Wind-Control Interceptor TRIGGERED: Override {original_action} -> {new_action}. Reasons: {reasons}")
            
            # 在报告头部附加震撼的强拦截风控警示横幅
            guardrail_banner = (
                "\n\n> [!CAUTION]\n"
                "> **【系统级硬性数学风控强行拦截提示】**\n"
                f"> 本股触发了系统底层的确定性数学风控阀门（触发原因：{'; '.join(reasons)}）。\n"
                f"> 尽管 AI 终审委员会偏向给出 **{original_action}** 的评判，数理风控层已强行将其篡改为 **{new_action}**，保障仓位安全。\n\n"
            )
            new_report = guardrail_banner + report_markdown
            return new_action, new_confidence, new_report

        return final_action, confidence, report_markdown

    async def run_decision(
        self,
        stock_code: str,
        tech_result: dict,
        fund_result: dict,
        sent_result: dict,
        skills_result: list
    ) -> Dict[str, Any]:
        """决策委员会终审会审"""
        pack = await self.get_context_pack(stock_code)

        # 整理大模型输入
        prompt = f"会审股票: {stock_code}\n\n"
        prompt += "【技术智能体诊断概要】\n"
        prompt += tech_result.get("report", "") + "\n\n"
        prompt += "【财务基本面智能体诊断概要】\n"
        prompt += fund_result.get("report", "") + "\n\n"
        prompt += "【舆情情绪智能体诊断概要】\n"
        prompt += sent_result.get("report", "") + "\n\n"
        prompt += "【YAML 交易策略判定结果】\n"
        prompt += json.dumps(skills_result, ensure_ascii=False) + "\n\n"
        prompt += "请作为终审主席给出表决结果，严格输出 JSON 格式（包含 final_action, confidence, report_markdown, technical_report, fundamental_report, sentiment_report, triggered_skills 等字段，不要包含 Markdown 语法外的信息）。"

        raw_response = await self.call_llm(prompt, json_mode=True)

        try:
            result = json.loads(raw_response)
            final_action = result.get("final_action", "HOLD").upper()
            confidence = float(result.get("confidence", 0.5))
            report_md = result.get("report_markdown", "分析报告生成受阻。")

            # 校验并补齐
            if final_action not in ["BUY", "SELL", "HOLD"]:
                final_action = "HOLD"

            # 注入数理风控拦截层
            final_action, confidence, report_md = self._apply_mathematical_guardrails(
                final_action=final_action,
                confidence=confidence,
                report_markdown=report_md,
                pack=pack
            )

            # 更新 JSON 中的覆写字段
            result["final_action"] = final_action
            result["confidence"] = confidence
            result["report_markdown"] = report_md
            result["technical_report"] = tech_result.get("report", "")
            result["fundamental_report"] = fund_result.get("report", "")
            result["sentiment_report"] = sent_result.get("report", "")
            result["triggered_skills"] = skills_result

            # 验证 Pydantic Schema
            DecisionResponse(**result)
            return result

        except Exception as e:
            logger.error(f"DecisionAgent final audit compilation failed: {e}", exc_info=True)
            # 纯数理一票否决 fallback (如果 LLM 发生解析异常)
            fallback_action = "HOLD"
            rsrs_data = pack.get("rsrs_data", {}) if pack else {}
            rsrs_score = rsrs_data.get("rsrs_score", 0.0)
            
            return {
                "final_action": fallback_action,
                "confidence": 0.5,
                "report_markdown": f"> [!WARNING]\n> **【决策中心编译异常】**\n> 终审决策层发生解析异常 ({str(e)})。已自动降级为 **HOLD**。请排查日志。\n> (当前 RSRS 评分: {rsrs_score:.2f})",
                "technical_report": tech_result.get("report", "无数据"),
                "fundamental_report": fund_result.get("report", "无数据"),
                "sentiment_report": sent_result.get("report", "无数据"),
                "triggered_skills": skills_result
            }
