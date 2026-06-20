import logging
import json
from typing import Dict, Any, AsyncGenerator
from services.ai_diagnoser import AIDiagnoser
from infrastructure.cache.redis_client import cache_manager

logger = logging.getLogger(__name__)


class AIWorkflowEngine:
    """
    AI 智能诊断工作流引擎 (AIWorkflowEngine)
    包含在线/离线多路由支持，并在输出端设置 Python 硬编码大模型护栏层 (Guardrail)。
    """

    def __init__(self, mode: str = "online"):
        self.mode = mode
        self.diagnoser = AIDiagnoser(mode=mode)

    async def _get_rsrs_score(self, stock_code: str, data: Dict[str, Any]) -> float:
        """从数据中或 Redis 缓存中获取当前的 RSRS 评分"""
        try:
            # 1. 尝试从 Redis 缓存中获取
            cache_key = f"stock_diagnose_pack:{stock_code}"
            pack = await cache_manager.get(cache_key)
            if pack and "rsrs_data" in pack:
                return float(pack["rsrs_data"].get("rsrs_score", 0.0))
            
            # 2. 如果 Redis 未命中，尝试利用 TechnicalAgent 从传入的原始 kline_data 中计算
            from services.agents.technical_agent import TechnicalAgent
            klines = data.get("kline_data", [])
            if not klines and "technical" in data:
                klines = data.get("technical", {}).get("kline_data", [])
            
            if klines:
                rsrs_res = TechnicalAgent.calculate_rsrs(klines)
                return float(rsrs_res.get("rsrs_score", 0.0))
        except Exception as e:
            logger.error(f"Error extracting RSRS score for guardrail: {e}")
        return 0.0

    def _apply_guardrail(self, result: Dict[str, Any], rsrs_score: float) -> Dict[str, Any]:
        """
        硬编码校验输出结果：如果决策为 BUY 但 RSRS 得分小于 -2.0，强行拦截为 HOLD。
        """
        if not result:
            return result

        final_action = result.get("final_action", "HOLD").upper()
        if final_action == "BUY" and rsrs_score < -2.0:
            stock_code = result.get("stock_code") or "未知"
            logger.warning(
                f"[GUARDRAIL OVERRIDE] Intercepted BUY action for stock {stock_code}. "
                f"RSRS Score: {rsrs_score:.2f} is in extreme danger zone (< -2.0). "
                f"Forcing decision override: BUY -> HOLD."
            )
            result["final_action"] = "HOLD"
            result["decision"] = "HOLD"
            result["confidence"] = 0.99
            result["confidence_score"] = 99
            
            guardrail_banner = (
                "\n\n> [!CAUTION]\n"
                "> **【系统大模型输出拦截护栏 (Guardrail) 警告】**\n"
                f"> 该个股虽然被大模型评判为 BUY，但在引擎输出端被硬编码安全护栏拦截！\n"
                f"> **拦截原因**：RSRS 斜率得分处于极度下行危险区 (当前评分 {rsrs_score:.2f} < -2.0)。\n"
                "> **风控操作**：系统已强行将决策覆写为 **HOLD**，防止在大盘/个股单边下跌趋势中发生盲目加仓，确保实盘与模拟盘资金安全。\n\n"
            )
            result["report_markdown"] = guardrail_banner + result.get("report_markdown", "")

        return result

    async def diagnose(self, stock_code: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """运行一次性全景诊断工作流，带硬编码风控护栏"""
        # 1. 运行底层 Multi-Agent 诊断
        result = await self.diagnoser.diagnose(stock_code, data)
        result["stock_code"] = stock_code
        
        # 2. 获取并校验 RSRS 评分
        rsrs_score = await self._get_rsrs_score(stock_code, data)
        
        # 3. 施加硬编码风控过滤
        result = self._apply_guardrail(result, rsrs_score)
        return result

    async def diagnose_stream(self, stock_code: str, data: Dict[str, Any]) -> AsyncGenerator[str, None]:
        """运行流式 SSE 诊断进度与结果，在输出端带硬编码风控护栏"""
        # 保存最后输出的决策对象，以便进行 guardrail 处理
        final_result = None
        rsrs_score = 0.0
        
        async for chunk in self.diagnoser.diagnose_stream(stock_code, data):
            try:
                line_data = json.loads(chunk.strip())
                if line_data.get("type") == "result":
                    final_result = line_data.get("result", {})
                    # 在最后输出前获取 RSRS 进行检验
                    rsrs_score = await self._get_rsrs_score(stock_code, data)
                    final_result = self._apply_guardrail(final_result, rsrs_score)
                    
                    yield json.dumps({
                        "type": "result",
                        "result": final_result
                    }) + "\n"
                else:
                    yield chunk
            except Exception as e:
                # 遇到解析问题或者不是 JSON，直接向下游 yield 原始数据
                yield chunk
