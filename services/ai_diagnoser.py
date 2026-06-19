import os
import json
import logging
from typing import Dict, Any
from openai import AsyncOpenAI
from datetime import datetime

logger = logging.getLogger(__name__)

class AIDiagnoser:
    def __init__(self):
        self.api_key = os.getenv("LLM_API_KEY")
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
        self.model = os.getenv("LLM_MODEL", "deepseek-chat")
        
        if self.api_key:
            self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        else:
            self.client = None

    async def diagnose(self, stock_code: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Feed all real multi-modal data to DeepSeek to get a reasoning chain and a trading decision.
        """
        if not self.client:
            logger.warning("DeepSeek API Key not configured. Skipping AI Diagnosis.")
            return {
                "decision": "NEUTRAL",
                "confidence_score": 0,
                "chain_of_thought": ["API Key not configured. Cannot perform AI Diagnosis."],
                "error": "LLM_API_KEY missing"
            }

        prompt = self._build_prompt(stock_code, data)
        
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是一个极度理性的全栈量化分析师。你需要综合基本面、技术面、情绪面提供专业投资决策报告。请严格输出JSON格式，不要包含任何markdown或额外解释。JSON的键必须是: 'decision' (如 STRONG BUY, BUY, NEUTRAL, SELL, STRONG SELL), 'confidence_score' (0-100之间的整数), 'accuracy_estimate' (字符串，如'85%'), 'chain_of_thought' (一个字符串数组，包含逐步的推理过程以及各个维度的专业决策报告)。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                response_format={ "type": "json_object" }
            )
            
            content = response.choices[0].message.content
            result = json.loads(content)
            
            # 补齐默认值
            if "decision" not in result:
                result["decision"] = "NEUTRAL"
            if "confidence_score" not in result:
                result["confidence_score"] = 50
            if "chain_of_thought" not in result:
                result["chain_of_thought"] = ["Failed to extract reasoning chain."]
                
            return result
        except Exception as e:
            logger.error(f"AI Diagnosis failed: {e}")
            return {
                "decision": "NEUTRAL",
                "confidence_score": 0,
                "chain_of_thought": [f"DeepSeek Analysis Exception: {str(e)}"],
                "error": str(e)
            }

    def _build_prompt(self, stock_code: str, data: Dict[str, Any]) -> str:
        """
        Construct a mega prompt with all collected real data.
        """
        tech = data.get("technical", {})
        fund = data.get("fundamental", {})
        sent = data.get("sentiment", {})

        prompt = f"分析目标: {stock_code}，时间: {datetime.now().strftime('%Y-%m-%d')}\n\n"

        prompt += "【技术面数据】\n"
        if tech.get("available") is False:
            prompt += "缺少技术面数据\n"
        else:
            prompt += f"- 来源: {tech.get('data_source')}, K线数量: {tech.get('data_points')}\n"
            prompt += f"- RSI(14): {tech.get('rsi14')}\n"
            prompt += f"- 总体信号: {tech.get('overall_signal')}\n"
            prompt += f"- 信号强度: {tech.get('signal_strength')}%\n"
            
        prompt += "\n【基本面数据 (妙想API)】\n"
        if fund.get("available") is False:
            prompt += "缺少基本面数据\n"
        else:
            prompt += json.dumps(fund, ensure_ascii=False) + "\n"

        prompt += "\n【情绪面数据 (股吧真实发帖提取)】\n"
        if sent.get("available") is False:
            prompt += "缺少情绪面数据\n"
        else:
            prompt += f"- 平均情绪得分: {sent.get('avg_score', 0):.2f} (-1到1之间，越大越乐观)\n"
            prompt += f"- 看多比例: {sent.get('bullish_ratio', 0)*100:.1f}%\n"
            prompt += f"- 看空比例: {sent.get('bearish_ratio', 0)*100:.1f}%\n"
            prompt += f"- 有效帖子样本量: {sent.get('total_posts', 0)}\n"

        prompt += "\n请基于以上多维度客观数据进行综合判断。注意: \n"
        prompt += "1. 如果技术面严重超买且情绪狂热，可能需要逆向思维(SELL)。\n"
        prompt += "2. 如果基本面稳健、技术面超卖且情绪极度悲观，可能是绝佳的(STRONG BUY)抄底机会。\n"
        prompt += "3. 在chain_of_thought中输出一份专业的决策报告，分段落详细说明：明确是否建议买入、基本面分析、技术面分析、情绪面分析、综合风险。\n"
        prompt += "4. 结合这三个维度的数据质量与典型形态，在JSON中添加 'accuracy_estimate' 字段，给出一个基于历史回测或经验的模拟准确率评估（例如 '82.5%'）。\n"
        
        return prompt
