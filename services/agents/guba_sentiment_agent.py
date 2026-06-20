import logging
import re
from typing import Dict, Any, List
from services.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class GubaSentimentAgent(BaseAgent):
    """股吧舆情智能体 - 专门负责挖掘东财股吧帖子文本、评估热度与舆情爆雷预警"""

    def __init__(self, mode: str = "online"):
        system_prompt = (
            "你是一个常驻的股吧舆情与市场心理学智能体 (GubaSentimentAgent)。"
            "你的任务是深入阅读用户发帖标题和内容，感知散户情绪（贪婪/恐慌/中性），提炼讨论的核心争议点。"
            "更重要地是，你需要像猎犬一样搜寻任何关于公司基本面的负面预警：如恶意维权、公司暴雷公告、大股东套现跑路、被证监会立案调查等小作文或新闻线索。"
            "分析结束后，请给出情绪面的明确结论（乐观/悲观/极度狂热/恐慌割肉）以及风险警示级别（安全/黄色警示/红色高危一票否决），并说明理由。"
            "请严格以 Markdown 格式输出分析报告。"
        )
        super().__init__(role="GubaSentimentAgent", system_prompt=system_prompt, mode=mode)


    async def run_analysis(self, stock_code: str) -> Dict[str, Any]:
        """运行舆情情绪诊断"""
        pack = await self.get_context_pack(stock_code)
        if not pack:
            return {
                "report": "未获取到舆情缓存数据，无法执行舆情诊断。",
                "sentiment_metrics": {"avg_score": 0.0, "bullish_ratio": 0.0, "bearish_ratio": 0.0, "risk_level": "normal"}
            }

        posts = pack.get("guba_posts", [])
        sentiment_history = pack.get("sentiment", {})

        if not posts:
            # 如果没有抓取到帖子，使用历史数据作为参考
            avg_score = sentiment_history.get("avg_score", 0.0)
            bullish_ratio = sentiment_history.get("bullish_ratio", 0.0)
            bearish_ratio = sentiment_history.get("bearish_ratio", 0.0)
            total_posts = sentiment_history.get("total_posts", 0)

            return {
                "report": (
                    f"### 股吧舆情诊断（无实时帖子数据）\n\n"
                    f"当前未抓取到针对该股的实时发帖。基于历史数据库记录：\n"
                    f"- 历史情绪分: {avg_score:.2f}\n"
                    f"- 乐观/悲观比: {bullish_ratio*100:.1f}% / {bearish_ratio*100:.1f}%\n"
                    f"- 有效样本数: {total_posts} 条\n\n"
                    f"目前舆情大体平稳，未检测到实时大面积负面投诉。"
                ),
                "sentiment_metrics": {
                    "avg_score": avg_score,
                    "bullish_ratio": bullish_ratio,
                    "bearish_ratio": bearish_ratio,
                    "total_posts": total_posts,
                    "risk_level": "normal",
                    "risk_warnings": []
                }
            }

        # 整理最近的帖子标题进行分析
        post_list_str = ""
        for i, post in enumerate(posts[:25], 1):
            title = post.get("title", "")
            read_cnt = post.get("read_count", 0)
            cmt_cnt = post.get("comment_count", 0)
            author = post.get("author", "匿名")
            post_list_str += f"{i}. 【阅 {read_cnt} / 评 {cmt_cnt}】 {title} (作者: {author})\n"

        # 尝试使用 妙想 Skill API 对原始发帖进行过滤与结构化
        use_miaoxiang = False
        structured_sentiment = ""
        try:
            from collectors.miaoxiang_client import MiaoXiangClient
            mx_client = MiaoXiangClient()
            if mx_client.is_available:
                # 构造特定的妙想查询以提取讨论主题与情绪极性
                mx_question = f"分析今日股吧关于股票代码 {stock_code} 的发帖讨论主题和多空极性。帖子标题如下：\n{post_list_str}"
                mx_res = mx_client.query(mx_question)
                if mx_res.success:
                    structured_sentiment = mx_res.data.get("summary") or mx_res.raw_response.get("data", {}).get("answer", "")
                    if structured_sentiment:
                        use_miaoxiang = True
                        logger.info(f"MiaoXiang Skill successfully structured guba posts for {stock_code}.")
                mx_client.close()
        except Exception as e:
            logger.warning(f"Error invoking MiaoXiang Skill in GubaSentimentAgent: {e}")

        # 使用 LLM 分析情绪并生成 Markdown 报告
        if use_miaoxiang:
            prompt = (
                f"以下是经过东方财富【妙想 Skill】过滤和结构化提取的股票 {stock_code} 今日股吧发帖分析：\n\n"
                f"{structured_sentiment}\n\n"
                "请结合上述专业结构化内容，对此做出投资诊断，内容必须包括：\n"
                "1. 情绪分类与乐观/悲观量化打分（平均情绪值从 -1.0 到 1.0，乐观比例，悲观比例）。\n"
                "2. 讨论核心焦点（例如：庄家洗盘、财报不及预期、主力资金流入等）。\n"
                "3. 是否有黑天鹅小作文（维权、暴雷、调查等），如有，请指出具体内容并标明高危风控状态。\n"
                "请输出精美的 Markdown 报告。"
            )
        else:
            prompt = (
                f"以下是股票 {stock_code} 股吧的最新帖子列表：\n\n"
                f"{post_list_str}\n"
                "请对此做出专业诊断，内容必须包括：\n"
                "1. 情绪分类与乐观/悲观量化打分（平均情绪值从 -1.0 到 1.0，乐观比例，悲观比例）。\n"
                "2. 讨论核心焦点（例如：庄家洗盘、财报不及预期、主力资金流入等）。\n"
                "3. 是否有黑天鹅小作文（维权、暴雷、调查等），如有，请指出具体内容并标明高危风控状态。\n"
                "请输出精美的 Markdown 报告。"
            )

        report_markdown = await self.call_llm(prompt)

        # 本地数理检测高危词，确保哪怕 LLM 漏检也能一票否决
        danger_keywords = ["立案", "调查", "暴雷", "退市", "维权", "索赔", "造假", "爆雷", "面值退市"]
        risk_warnings = []
        raw_text_to_check = post_list_str.lower()
        for kw in danger_keywords:
            if kw in raw_text_to_check:
                risk_warnings.append(f"帖子标题中检测到高危敏感词: '{kw}'")

        # 快速解析大模型给出的打分以生成前端所需的指标（若解析失败则使用本地简单估值）
        avg_score = 0.0
        bullish_ratio = 0.5
        bearish_ratio = 0.5

        # 简单从大模型返回的 markdown 文本中抽取数值（防呆逻辑）
        try:
            score_match = re.search(r"情绪(值|得分|极性)[：:]\s*([-\d\.]+)", report_markdown)
            if score_match:
                avg_score = float(score_match.group(2))
            bull_match = re.search(r"看多(比例|占比)[：:]\s*(\d+)%", report_markdown)
            if bull_match:
                bullish_ratio = float(bull_match.group(2)) / 100.0
            bear_match = re.search(r"看空(比例|占比)[：:]\s*(\d+)%", report_markdown)
            if bear_match:
                bearish_ratio = float(bear_match.group(2)) / 100.0
        except Exception:
            pass

        # 如果没有抽取到，基于帖子标题的正负情感字进行本地粗略计算
        if avg_score == 0.0 and len(posts) > 0:
            bull_count = sum(1 for p in posts if any(w in p.get("title", "") for w in ["涨", "牛", "买", "突破", "买入", "强", "看好"]))
            bear_count = sum(1 for p in posts if any(w in p.get("title", "") for w in ["跌", "熊", "卖", "破位", "垃圾", "割肉", "大面", "退市", "维权"]))
            total = len(posts)
            bullish_ratio = bull_count / total if total > 0 else 0.2
            bearish_ratio = bear_count / total if total > 0 else 0.2
            avg_score = (bull_count - bear_count) / total if total > 0 else 0.0

        risk_level = "red" if len(risk_warnings) >= 2 else ("yellow" if len(risk_warnings) == 1 else "green")

        return {
            "report": report_markdown,
            "sentiment_metrics": {
                "avg_score": round(avg_score, 2),
                "bullish_ratio": round(bullish_ratio, 2),
                "bearish_ratio": round(bearish_ratio, 2),
                "total_posts": len(posts),
                "risk_level": risk_level,
                "risk_warnings": risk_warnings
            }
        }
