import numpy as np
import pandas as pd
import logging
from typing import Dict, Any
from services.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class TechnicalAgent(BaseAgent):
    """技术指标智能体 - 专门负责分析 RSRS 阻力支撑强度与技术面经典指标"""

    def __init__(self, mode: str = "online"):
        system_prompt = (
            "你是一个常驻的技术面量化分析智能体 (TechnicalAgent)。"
            "你精通技术分析，尤其是 RSRS 阻力支撑相对强度模型，以及均线排列、MACD、RSI、KDJ、BOLL 等技术形态。"
            "你需要根据个股最新的量价快照和技术指标，给出极度专业、深度的技术面诊断分析。"
            "分析中必须明确提及：RSRS强弱与趋势阶段、均线排列特征（多头/空头排列）、超买超卖状态，并给出技术层面的明确投资态度（看多、看空、中性观望）。"
            "请严格以 Markdown 格式输出分析，排版要精美、干练。"
        )
        super().__init__(role="TechnicalAgent", system_prompt=system_prompt, mode=mode)


    @staticmethod
    def calculate_rsrs(klines: list) -> Dict[str, Any]:
        """计算 RSRS (Resistance Support Relative Strength) 阻力支撑相对强度指标"""
        if not klines or len(klines) < 25:
            return {
                "beta": 1.0,
                "rsrs_score": 0.0,
                "signal": "K线数据不足，无法计算RSRS"
            }

        try:
            # 兼容不同来源的K线字段名
            highs = []
            lows = []
            for k in klines:
                high = k.get("high_price") or k.get("high") or 0.0
                low = k.get("low_price") or k.get("low") or 0.0
                highs.append(float(high))
                lows.append(float(low))

            highs = np.array(highs)
            lows = np.array(lows)

            N = 20  # 回归窗口
            M = min(60, len(highs) - N)  # 标准化窗口

            betas = []
            for i in range(N - 1, len(highs)):
                y = highs[i - N + 1: i + 1]
                x = lows[i - N + 1: i + 1]

                x_mean = np.mean(x)
                y_mean = np.mean(y)

                cov_xy = np.sum((x - x_mean) * (y - y_mean))
                var_x = np.sum((x - x_mean) ** 2)

                if var_x > 1e-10:
                    beta = cov_xy / var_x
                else:
                    beta = 1.0
                betas.append(beta)

            if len(betas) < 5:
                return {
                    "beta": 1.0,
                    "rsrs_score": 0.0,
                    "signal": "有效回归周期过少"
                }

            betas = np.array(betas)
            M = min(M, len(betas))

            beta_series = pd.Series(betas)
            rolling_mean = beta_series.rolling(window=M, min_periods=1).mean()
            rolling_std = beta_series.rolling(window=M, min_periods=1).std()

            beta_std_val = rolling_std.iloc[-1]
            if beta_std_val is None or beta_std_val == 0 or np.isnan(beta_std_val):
                rsrs_score = 0.0
            else:
                rsrs_score = (betas[-1] - rolling_mean.iloc[-1]) / beta_std_val

            latest_beta = betas[-1]

            if rsrs_score > 2.0:
                signal = "强阻力突破（极强看多）"
            elif rsrs_score > 1.0:
                signal = "阻力减弱偏多"
            elif rsrs_score > 0.0:
                signal = "中性偏强"
            elif rsrs_score > -1.0:
                signal = "中性偏弱"
            elif rsrs_score > -2.0:
                signal = "支撑增强偏空"
            else:
                signal = "强支撑压制（极强看空）"

            return {
                "beta": round(float(latest_beta), 4),
                "rsrs_score": round(float(rsrs_score), 4),
                "signal": signal
            }
        except Exception as e:
            logger.error(f"Error calculating RSRS: {e}", exc_info=True)
            return {
                "beta": 1.0,
                "rsrs_score": 0.0,
                "signal": f"计算异常: {str(e)}"
            }

    async def run_analysis(self, stock_code: str) -> Dict[str, Any]:
        """运行技术分析"""
        pack = await self.get_context_pack(stock_code)
        if not pack:
            return {
                "report": "未获取到个股技术缓存数据，无法进行技术面分析。",
                "rsrs": {"beta": 1.0, "rsrs_score": 0.0, "signal": "无数据"}
            }

        klines = pack.get("kline_data", [])
        tech = pack.get("technical", {})

        # 计算 RSRS
        rsrs_result = self.calculate_rsrs(klines)

        # 构造 prompt
        prompt = f"对股票 {stock_code} 进行技术面会诊：\n\n"
        prompt += "【最新量价与技术指标快照】\n"
        prompt += f"- 均线走势: MA5={tech.get('ma_values', {}).get('MA5')}, MA10={tech.get('ma_values', {}).get('MA10')}, MA20={tech.get('ma_values', {}).get('MA20')}, MA60={tech.get('ma_values', {}).get('MA60')}\n"
        prompt += f"- RSI(14) 超买超卖指标: {tech.get('indicators', {}).get('rsi14')}\n"
        prompt += f"- MACD 指标: DIF={tech.get('indicators', {}).get('macd_dif')}, DEA={tech.get('indicators', {}).get('macd_dea')}, HIST={tech.get('indicators', {}).get('macd_hist')}\n"
        prompt += f"- KDJ 指标: K={tech.get('indicators', {}).get('kdj_k')}, D={tech.get('indicators', {}).get('kdj_d')}, J={tech.get('indicators', {}).get('kdj_j')}\n"
        prompt += f"- 总体技术信号: {tech.get('indicators', {}).get('overall_signal')} (强度 {tech.get('indicators', {}).get('signal_strength')}%)\n"
        prompt += f"- RSRS 斜率指标: β斜率={rsrs_result['beta']}, RSRS标准化评分={rsrs_result['rsrs_score']} ({rsrs_result['signal']})\n\n"
        prompt += "请给出专业判断并输出精美的 Markdown 技术报告。"

        report_markdown = await self.call_llm(prompt)

        return {
            "report": report_markdown,
            "rsrs": rsrs_result
        }
