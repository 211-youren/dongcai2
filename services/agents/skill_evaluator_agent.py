import os
import yaml
import logging
from typing import Dict, Any, List
from services.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class SkillEvaluatorAgent(BaseAgent):
    """自然语言策略规则评估智能体 - 作为规则编译器判定是否触发高级战术技能"""

    def __init__(self, mode: str = "online"):
        system_prompt = (
            "你是一个自然语言交易规则编译器智能体 (SkillEvaluatorAgent)。"
            "你负责读取以 YAML 格式描述的交易逻辑与核心触发条件（自然语言描述的交易规则），"
            "并结合股票近期的K线序列、主力资金流速、经典指标和舆情信息，逐条评判该股票是否触发了这些高级策略战术。"
            "你需要输出标准的 JSON 格式字典，说明每个策略的匹配结果。"
            "JSON 的格式必须是: "
            "{\"evaluations\": [{\"name\": \"策略名\", \"triggered\": true/false, \"confidence\": 0-1之间浮点数, \"reason\": \"匹配或拒绝的具体数据论据\"}]}"
            "请严格只输出这个 JSON，不要包含 Markdown 标记或其它解释文本。"
        )
        super().__init__(role="SkillEvaluatorAgent", system_prompt=system_prompt, mode=mode)


    def _load_yaml_skills(self) -> List[Dict[str, Any]]:
        """从 strategies/yaml_skills/ 目录下加载所有策略规则"""
        skills = []
        skills_dir = os.path.join("strategies", "yaml_skills")
        if not os.path.exists(skills_dir):
            logger.warning(f"Strategy directory {skills_dir} does not exist.")
            return skills

        for filename in os.listdir(skills_dir):
            if filename.endswith(".yaml") or filename.endswith(".yml"):
                filepath = os.path.join(skills_dir, filename)
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                        if data and "name" in data and "rules" in data:
                            skills.append(data)
                except Exception as e:
                    logger.error(f"Failed to load YAML skill {filename}: {e}")
        return skills

    async def run_evaluation(self, stock_code: str, tech_result: dict, fund_result: dict, sent_result: dict) -> List[Dict[str, Any]]:
        """对照 K线、指标、财报与舆情，评估触发的策略列表"""
        pack = await self.get_context_pack(stock_code)
        if not pack:
            return []

        klines = pack.get("kline_data", [])
        fund = pack.get("fundamental", {})
        
        # 获取最近 5 日 K 线和成交量，用于规则比对
        recent_k_summary = []
        for k in klines[-5:]:
            date_str = k.get("timestamp", "")[:10]
            close = k.get("close_price") or k.get("close") or 0.0
            vol = k.get("volume") or 0
            open_p = k.get("open_price") or k.get("open") or 0.0
            high_p = k.get("high_price") or k.get("high") or 0.0
            low_p = k.get("low_price") or k.get("low") or 0.0
            recent_k_summary.append(
                f"日期: {date_str}, 开盘: {open_p}, 收盘: {close}, 最高: {high_p}, 最低: {low_p}, 成交量: {vol}手"
            )

        # 加载 YAML Skills
        skills = self._load_yaml_skills()
        if not skills:
            logger.warning("No YAML strategies found to evaluate.")
            return []

        # 整理合并后的客观特征数据包
        prompt = f"正在评估股票: {stock_code}\n\n"
        prompt += "【最新 5 日 K 线走势及成交量】\n"
        prompt += "\n".join(recent_k_summary) + "\n\n"
        prompt += "【技术专家智能体评估快照】\n"
        prompt += f"- RSRS 评分: {tech_result.get('rsrs', {}).get('rsrs_score')} ({tech_result.get('rsrs', {}).get('signal')})\n"
        prompt += f"- 总体技术指标信号: {pack.get('technical', {}).get('indicators', {}).get('overall_signal')}\n\n"
        prompt += "【财务专家智能体评估快照】\n"
        dupont_decomp = fund_result.get("dupont", {}).get("dupont_decomposition", {}).get("current_period", {})
        prompt += f"- 杜邦因子: 净利率={dupont_decomp.get('net_profit_margin')}%, 周转率={dupont_decomp.get('asset_turnover')}次, 权益乘数={dupont_decomp.get('equity_multiplier')}倍\n"
        prompt += f"- 财务风险等级: {fund_result.get('dupont', {}).get('quality_assessment', {}).get('grade')}\n\n"
        prompt += "【舆情专家智能体评估快照】\n"
        prompt += f"- 股吧平均情绪分: {sent_result.get('sentiment_metrics', {}).get('avg_score')} (-1.0 到 1.0)\n"
        prompt += f"- 看多/看空比例: {sent_result.get('sentiment_metrics', {}).get('bullish_ratio')*100:.1f}% / {sent_result.get('sentiment_metrics', {}).get('bearish_ratio')*100:.1f}%\n"
        prompt += f"- 舆情预警等级: {sent_result.get('sentiment_metrics', {}).get('risk_level')} (敏感词: {sent_result.get('sentiment_metrics', {}).get('risk_warnings')})\n\n"
        
        prompt += "【待评估的自然语言 YAML 交易技能规则】\n"
        for i, skill in enumerate(skills, 1):
            prompt += f"--- 规则 {i}: {skill['name']} ---\n"
            prompt += f"策略描述: {skill['description']}\n"
            prompt += f"规则细节: \n{skill['rules']}\n\n"

        prompt += "请根据提供的客观数据，严谨分析该股当前是否契合各项 YAML 策略，严格按照 JSON 模式输出 evaluations 字典。"

        try:
            raw_response = await self.call_llm(prompt, json_mode=True)
            # 解析 JSON
            import json
            result = json.loads(raw_response)
            evaluations = result.get("evaluations", [])
            
            # 如果大模型返回的键名不对，做防呆矫正
            for item in evaluations:
                if "triggered" not in item:
                    item["triggered"] = False
                if "confidence" not in item:
                    item["confidence"] = 0.0
                if "reason" not in item:
                    item["reason"] = "无具体理由"
            return evaluations
        except Exception as e:
            logger.error(f"Failed to compile YAML rules via LLM: {e}", exc_info=True)
            # 默认 fallback
            return [
                {
                    "name": skill["name"],
                    "triggered": False,
                    "confidence": 0.0,
                    "reason": f"规则评测异常: {str(e)}"
                }
                for skill in skills
            ]
