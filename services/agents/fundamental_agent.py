import logging
from typing import Dict, Any, List
from services.agents.base_agent import BaseAgent
from services.stock_analysis.dupont_analysis import DuPontAnalyzer, get_dupont_analysis

logger = logging.getLogger(__name__)


class FundamentalAgent(BaseAgent):
    """基本面财务智能体 - 专门负责分析杜邦财务拆解、盈利能力及偿债/杠杆风险"""

    def __init__(self, mode: str = "online"):
        system_prompt = (
            "你是一个常驻的基本面财务量化分析智能体 (FundamentalAgent)。"
            "你精通杜邦分析法 (DuPont Analysis)，擅长将 ROE 拆解为净利润率、资产周转率、权益乘数三驾马车进行剖析。"
            "你需要根据个股的杜邦分析计算结果与基本面硬数据，分析该公司的核心盈利驱动力（如：利润率驱动、运营周转驱动、财务杠杆驱动），并评估杠杆风险、周转效率变化及估值是否合理。"
            "请以 Markdown 格式输出专业且结构清晰的基本面诊断报告。"
        )
        super().__init__(role="FundamentalAgent", system_prompt=system_prompt, mode=mode)


    def _extract_reports_from_cache(self, fund_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从缓存基本面数据中解析出适合 DuPontAnalyzer 的财报数据列表"""
        reports = []

        # 尝试从真实妙想数据表格中提取三期财务数据
        financial_cat = fund_data.get("financial", {})
        if financial_cat.get("available") and financial_cat.get("data"):
            tables = financial_cat.get("data")
            for table in tables:
                columns = table.get("columns") or []
                records = table.get("data") or []
                if not columns or not records:
                    continue

                # 寻找日期/报告期列名
                period_col = None
                for col in columns:
                    if any(k in col for k in ["报告期", "截止日期", "时间", "年度", "日期"]):
                        period_col = col
                        break

                for rec in records:
                    date_str = str(rec.get(period_col) or "").replace("-", "").strip()
                    if not date_str or len(date_str) < 6:
                        continue

                    # 尝试抽取各项指标值（如果有的话）
                    # 也可以根据 ROE, Margin, Turnover, Multiplier 反向构建数学比例以防原始报表总额缺漏
                    reports.append({
                        "report_date": date_str[:8],
                        "total_revenue": self._find_numeric(rec, columns, ["营业总收入", "营业收入", "收入"]),
                        "net_profit": self._find_numeric(rec, columns, ["净利润", "归母净利润"]),
                        "total_assets": self._find_numeric(rec, columns, ["总资产", "资产总额"]),
                        "equity": self._find_numeric(rec, columns, ["净资产", "所有者权益", "股东权益"])
                    })

        # 排序
        reports = [r for r in reports if r.get("report_date")]
        reports.sort(key=lambda x: x["report_date"])

        # 兜底：若解析不到完整的数值总额，但 main.py 提取到了杜邦三因子百分比，进行高保真数学转换
        if not reports or len(reports) == 0:
            margin = fund_data.get("NetProfitMargin") or fund_data.get("net_profit_margin") or 10.0
            turnover = fund_data.get("AssetTurnover") or fund_data.get("asset_turnover") or 0.5
            multiplier = fund_data.get("EquityMultiplier") or fund_data.get("equity_multiplier") or 1.5

            try:
                margin_val = float(str(margin).replace("%", ""))
                turnover_val = float(turnover)
                multiplier_val = float(multiplier)
            except Exception:
                margin_val, turnover_val, multiplier_val = 10.0, 0.5, 1.5

            # 数学还原：设 revenue=100.0, 则净利润=100*margin/100, 资产=100/turnover, 权益=资产/multiplier
            revenue = 100.0
            profit = revenue * (margin_val / 100.0)
            assets = revenue / turnover_val if turnover_val > 0 else 200.0
            equity = assets / multiplier_val if multiplier_val > 0 else 100.0

            reports = [{
                "report_date": "20241231",
                "total_revenue": revenue,
                "net_profit": profit,
                "total_assets": assets,
                "equity": equity
            }]

        return reports

    @staticmethod
    def _find_numeric(record: dict, columns: list, keywords: list) -> float:
        for col in columns:
            if any(k in col for k in keywords):
                val = record.get(col)
                if val is not None:
                    try:
                        return float(str(val).replace(",", "").replace("%", "").strip())
                    except ValueError:
                        pass
        return 0.0

    async def run_analysis(self, stock_code: str) -> Dict[str, Any]:
        """执行基本面杜邦财务分析"""
        pack = await self.get_context_pack(stock_code)
        if not pack:
            return {
                "report": "未获取到基本面数据，无法执行财务诊断。",
                "dupont": {}
            }

        fund = pack.get("fundamental", {})
        if not fund or fund.get("available") is False:
            return {
                "report": "该股基本面数据暂时缺失（MX_APIKEY 未配置或查询超时）。",
                "dupont": {}
            }

        # 获取历史报告列表并调用 DuPontAnalyzer
        reports = self._extract_reports_from_cache(fund)
        current_report = reports[-1]
        historical_reports = reports[:-1] if len(reports) > 1 else None

        # 动态价格与市值
        market_cap = None
        price = None
        basic_cat = fund.get("basic", {})
        if basic_cat.get("available") and basic_cat.get("data"):
            try:
                tables = basic_cat.get("data")
                if tables:
                    records = tables[0].get("data", [])
                    if records:
                        row = records[0]
                        # 查找总市值与最新价
                        for k, v in row.items():
                            if "总市值" in k:
                                market_cap = float(str(v).replace("亿", "").replace(",", "").strip())
                            if "最新价" in k or "价格" in k:
                                price = float(str(v).strip())
            except Exception:
                pass

        try:
            # 计算杜邦分析
            dupont_output = await get_dupont_analysis(
                stock_code=stock_code,
                company_name=fund.get("stock_name", "未知公司"),
                current_report=current_report,
                historical_reports=historical_reports,
                market_cap=market_cap,
                current_price=price
            )
        except Exception as e:
            logger.error(f"DuPont Analysis calculation failed: {e}", exc_info=True)
            dupont_output = {
                "dupont_decomposition": {
                    "current_period": {
                        "net_profit_margin": fund.get("NetProfitMargin", 0.0),
                        "asset_turnover": fund.get("AssetTurnover", 0.0),
                        "equity_multiplier": fund.get("EquityMultiplier", 0.0),
                        "roe": fund.get("ROE", 0.0),
                    }
                },
                "quality_assessment": {"score": 50, "grade": "C", "signal": "low_quality", "interpretation": "计算受限"},
                "risk_warnings": [f"杜邦指标本地计算异常: {str(e)}"]
            }

        # 构造 prompt
        prompt = f"对股票 {stock_code} ({fund.get('stock_name', '未知')}) 进行基本面杜邦会诊：\n\n"
        prompt += "【最新估值与估算三因子数据】\n"
        prompt += f"- 动态估值: PE(TTM)={fund.get('PE', 'N/A')}, PB={fund.get('PB', 'N/A')}, ROE={fund.get('ROE', 'N/A')}%\n"
        decomp = dupont_output.get("dupont_decomposition", {}).get("current_period", {})
        prompt += f"- 杜邦因子分解: 净利率={decomp.get('net_profit_margin') or fund.get('NetProfitMargin') or 0.0}%, 资产周转率={decomp.get('asset_turnover') or fund.get('AssetTurnover') or 0.0}次, 权益乘数={decomp.get('equity_multiplier') or fund.get('EquityMultiplier') or 0.0}倍\n"
        prompt += f"- 质量评级: 综合评分={dupont_output.get('quality_assessment', {}).get('score')} 分 ({dupont_output.get('quality_assessment', {}).get('grade')})\n"
        prompt += f"- 财务诊断信号: {dupont_output.get('quality_assessment', {}).get('signal')} ({dupont_output.get('quality_assessment', {}).get('interpretation')})\n"
        warnings = dupont_output.get("risk_warnings", [])
        if warnings:
            prompt += f"- 财务警示信号: {'; '.join(warnings)}\n\n"
        prompt += "请给出深度杜邦财务拆解剖析及基本面操作意见。请输出精美的 Markdown 报告。"

        report_markdown = await self.call_llm(prompt)

        return {
            "report": report_markdown,
            "dupont": dupont_output
        }
