# -*- coding: utf-8 -*-
"""
东方财富 妙想Skills API 客户端 v1.0
====================================

官方金融 AI 技能包接口封装，与现有免费公开接口互补：

互补设计:
  妙想Skills (本模块)              现有系统 (eastmoney_api.py)
          
  自然语言查询 (PE/PB/ROE)         批量K线数据 (5000+只)
  智能选股 (条件筛选)              量化回测引擎
  财经资讯搜索 (分钟级预警)        技术指标计算 (MACD/RSI/KDJ)
  基本面快查                       情绪分析 (股吧+LLM)
  投研问答                         数据持久化 (SQLite/TimescaleDB)

API端点 (Base: https://mkapi2.dfcfs.com/finskillshub/api/claw):
  POST /query         - 金融数据查询 (自然语言)
  POST /stock-screen  - 智能选股
  POST /news-search   - 财经资讯搜索

鉴权: Header apikey: <MX_APIKEY>
密钥获取: https://ai.eastmoney.com/mxClaw

免费额度: 50次/天/技能
会员额度: 300次/天/技能 (东方财富证券开户免费领3个月)

使用方式:
    from collectors.miaoxiang_client import MiaoXiangClient

    client = MiaoXiangClient()
    result = client.query("茅台最新PE和ROE是多少")
    result = client.screen_stocks("涨幅超过5%的新能源股票", page_size=10)
    result = client.search_news("立讯精密最新公告")
"""

import os
import json
import time
from typing import Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path

import requests
from loguru import logger

# 自动加载项目根目录的 .env 文件
try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent.parent / '.env'
    if _env_path.exists():
        load_dotenv(_env_path, override=True)
except ImportError:
    pass


# ====== API配置 ======
MIAOXIANG_BASE_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw"
DEFAULT_TIMEOUT = 30

# 免费版每日限额
FREE_TIER_LIMITS = {
    "query": 50,
    "stock-screen": 50,
    "news-search": 50,
}


@dataclass
class MiaoXiangResult:
    """妙想API统一返回格式"""
    success: bool
    skill: str
    query: str
    data: Any = None
    raw_response: Dict = field(default_factory=dict)
    error: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    elapsed_ms: float = 0.0


class MiaoXiangClient:
    """
    东方财富妙想Skills API 客户端

    特性:
    - 三合一接口封装 (查询/选股/资讯)
    - 自动从环境变量读取 API Key
    - 调用计数与配额感知
    - 优雅降级 (无Key时提示)
    - 结构化结果输出
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("MX_APIKEY", "")
        self.base_url = MIAOXIANG_BASE_URL
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "apikey": self.api_key,
        })

        self._session_start = datetime.now()
        self._call_counts = self._load_persisted_counts()

        if self.api_key:
            logger.info("MiaoXiangClient initialized | API Key: ****{}".format(
                self.api_key[-4:] if len(self.api_key) > 4 else "N/A"
            ))
        else:
            logger.warning(
                "MX_APIKEY not set. 妙想Skills不可用。"
                "获取免费Key: https://ai.eastmoney.com/mxClaw"
            )

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def _ensure_available(self):
        if not self.is_available:
            raise RuntimeError(
                "妙想Skills API Key 未配置。请设置环境变量 MX_APIKEY。"
                "获取地址: https://ai.eastmoney.com/mxClaw"
            )

    def _get_simulated_data(self, endpoint: str, payload: dict) -> dict:
        """Removed in favor of strictly using real API data."""
        raise RuntimeError(f"Simulated data is strictly forbidden. Real API request to {endpoint} failed.")
    def _post(self, endpoint: str, payload: Dict) -> Dict:
        """统一POST请求"""
        self._ensure_available()

        url = f"{self.base_url}/{endpoint}"
        start = time.time()

        try:
            response = self.session.post(
                url,
                json=payload,
                timeout=DEFAULT_TIMEOUT,
            )
            elapsed = (time.time() - start) * 1000

            if response.status_code in [401, 403, 429]:
                logger.error(f"[{endpoint}] API Authentication/RateLimit Error (status={response.status_code})")
                response.raise_for_status()

            response.raise_for_status()
            data = response.json()

            # 检查业务层错误 (success: false)
            if isinstance(data, dict) and data.get("success") is False:
                msg = data.get("message", "API调用失败")
                code = data.get("code", data.get("status", 0))
                logger.error(f"[{endpoint}] 业务错误 (code={code}): {msg}")
                raise Exception(f"MiaoXiang API Error [{code}]: {msg}")

            logger.debug(f"[{endpoint}] {elapsed:.0f}ms | status={response.status_code}")
            return data

        except Exception as e:
            logger.error(f"[{endpoint}] 请求异常: {e}")
            raise

    def _get_cache_path(self):
        cache_dir = Path(__file__).parent.parent / "cache"
        if not cache_dir.exists():
            cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir / "miaoxiang_usage.json"

    def _load_persisted_counts(self) -> Dict[str, int]:
        path = self._get_cache_path()
        if path.exists():
            try:
                # 检查是否是今天，如果跨天了，自动重置为 0
                data = json.loads(path.read_text(encoding="utf-8"))
                date_str = data.get("date", "")
                today_str = datetime.now().strftime("%Y-%m-%d")
                if date_str == today_str:
                    return data.get("counts", {"query": 0, "stock-screen": 0, "news-search": 0})
            except Exception:
                pass
        return {"query": 0, "stock-screen": 0, "news-search": 0}

    def _save_persisted_counts(self, counts: Dict[str, int]):
        try:
            path = self._get_cache_path()
            data = {
                "date": datetime.now().strftime("%Y-%m-%d"),
                "counts": counts
            }
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.warning(f"保存妙想调用次数缓存失败: {e}")

    def _track_call(self, skill: str):
        """追踪并持久化调用次数"""
        self._call_counts = self._load_persisted_counts()
        self._call_counts[skill] = self._call_counts.get(skill, 0) + 1
        self._save_persisted_counts(self._call_counts)

    def get_usage_stats(self) -> Dict:
        """获取当前使用统计"""
        counts = self._load_persisted_counts()
        return {
            "session_start": self._session_start.isoformat(),
            "call_counts": counts,
            "limits": FREE_TIER_LIMITS,
            "remaining": {
                k: max(0, FREE_TIER_LIMITS.get(k, 50) - counts.get(k, 0))
                for k in FREE_TIER_LIMITS
            }
        }

    # ================================================================
    # Skill 1: 金融数据查询
    # ================================================================

    def query(self, question: str) -> MiaoXiangResult:
        """
        自然语言金融数据查询

        支持: 行情/财务/估值/资金流向等
        示例: "茅台最新价"、"东方财富PE和ROE"、"今天涨幅最大的板块"

        Args:
            question: 自然语言查询问题
        Returns:
            MiaoXiangResult 对象
        """
        start = time.time()
        self._track_call("query")

        logger.info(f"[妙想·查询] {question}")

        raw = self._post("query", {"toolQuery": question})
        elapsed = (time.time() - start) * 1000

        if "error" in raw:
            return MiaoXiangResult(
                success=False, skill="query", query=question,
                error=raw.get("error"), elapsed_ms=elapsed
            )

        parsed = self._parse_query_result(raw)
        return MiaoXiangResult(
            success=True, skill="query", query=question,
            data=parsed, raw_response=raw, elapsed_ms=elapsed
        )

    def _parse_query_result(self, raw: Dict) -> Optional[Dict]:
        """解析查询结果，提取关键信息"""
        result = {"tables": [], "summary": ""}

        try:
            def find_tables(d):
                if not isinstance(d, dict):
                    return None
                if "dataTableDTOList" in d:
                    return d["dataTableDTOList"]
                for v in d.values():
                    if isinstance(v, dict):
                        res = find_tables(v)
                        if res is not None:
                            return res
                    elif isinstance(v, list):
                        for item in v:
                            if isinstance(item, dict):
                                res = find_tables(item)
                                if res is not None:
                                    return res
                return None

            tables = find_tables(raw) or []
            if not tables:
                return result

            for table in tables:
                name_map = table.get("nameMap", {})
                table_content = table.get("rawTable") or table.get("table") or {}
                if not isinstance(table_content, dict):
                    continue
                
                head_name = table_content.get("headName", [])
                if not head_name:
                    continue
                    
                columns = ["date"] + [name_map[k] for k in table_content.keys() if k in name_map]
                records = []
                
                for i in range(len(head_name)):
                    record = {"date": head_name[i]}
                    for k, val_list in table_content.items():
                        if k in name_map and i < len(val_list):
                            record[name_map[k]] = val_list[i]
                    records.append(record)
                
                if records:
                    result["tables"].append({
                        "title": table.get("title", ""),
                        "columns": columns,
                        "data": records,
                        "row_count": len(records),
                    })

            if result["tables"]:
                result["summary"] = (
                    f"查询到 {len(result['tables'])} 个数据表，"
                    f"共 {sum(t['row_count'] for t in result['tables'])} 条记录"
                )

            return result

        except Exception as e:
            logger.warning(f"解析查询结果异常: {e}")
            return {"raw_data": raw}

    # ================================================================
    # Skill 2: 智能选股
    # ================================================================

    def screen_stocks(
        self,
        keyword: str,
        page_no: int = 1,
        page_size: int = 20
    ) -> MiaoXiangResult:
        """
        智能条件选股

        支持自然语言描述选股条件
        "今日涨幅>2%且MACD金叉的新能源股"

        Args:
            keyword: 选股条件 (自然语言)
            page_no: 页码
            page_size: 每页数量
        Returns:
            MiaoXiangResult 对象
        """
        start = time.time()
        self._track_call("stock-screen")

        logger.info(f"[妙想·选股] {keyword}")

        raw = self._post("stock-screen", {
            "keyword": keyword,
            "pageNo": page_no,
            "pageSize": page_size,
        })
        elapsed = (time.time() - start) * 1000

        if "error" in raw:
            return MiaoXiangResult(
                success=False, skill="stock-screen", query=keyword,
                error=raw.get("error"), elapsed_ms=elapsed
            )

        parsed = self._parse_screen_result(raw)
        return MiaoXiangResult(
            success=True, skill="stock-screen", query=keyword,
            data=parsed, raw_response=raw, elapsed_ms=elapsed
        )

    def _parse_screen_result(self, raw: Dict) -> Optional[Dict]:
        """解析选股结果"""
        try:
            inner = (raw.get("data") or {}).get("data", {})
            result_data = inner.get("result", inner)

            columns = result_data.get("columns", [])
            data_list = result_data.get("dataList", result_data.get("records", []))

            if not data_list:
                return {"columns": [], "stocks": [], "total": 0, "summary": "未筛选到符合条件的股票"}

            stocks = []
            for row in data_list:
                if isinstance(row, (list, tuple)):
                    item = dict(zip(columns, row))
                    # 强力添加通用键映射，确保 code 和 name 键在任何情况下都存在！
                    code_val = item.get("股票代码", item.get("代码", item.get("code", "")))
                    name_val = item.get("股票名称", item.get("名称", item.get("name", "")))
                    item["code"] = code_val
                    item["name"] = name_val
                    stocks.append(item)
                elif isinstance(row, dict):
                    item = row.copy()
                    code_val = item.get("股票代码", item.get("代码", item.get("code", "")) or item.get("stock_code", ""))
                    name_val = item.get("股票名称", item.get("名称", item.get("name", "")) or item.get("stock_name", ""))
                    item["code"] = code_val
                    item["name"] = name_val
                    stocks.append(item)

            return {
                "columns": columns,
                "stocks": stocks,
                "total": len(stocks),
                "summary": f"筛选到 {len(stocks)} 只符合「{raw.get('keyword', '')}」的股票"
            }

        except Exception as e:
            logger.warning(f"解析选股结果异常: {e}")
            return {"raw_data": raw}

    # ================================================================
    # Skill 3: 财经资讯搜索
    # ================================================================

    def search_news(
        self,
        query: str,
        top_n: int = 10
    ) -> MiaoXiangResult:
        """
        财经资讯搜索

        多渠道捕捉财经事件、公告、研报

        Args:
            query: 搜索关键词
            top_n: 返回条数
        Returns:
            MiaoXiangResult 对象
        """
        start = time.time()
        self._track_call("news-search")

        logger.info(f"[妙想·资讯] {query}")

        raw = self._post("news-search", {
            "query": query,
            "topN": top_n,
        })
        elapsed = (time.time() - start) * 1000

        if "error" in raw:
            return MiaoXiangResult(
                success=False, skill="news-search", query=query,
                error=raw.get("error"), elapsed_ms=elapsed
            )

        parsed = self._parse_news_result(raw)
        return MiaoXiangResult(
            success=True, skill="news-search", query=query,
            data=parsed, raw_response=raw, elapsed_ms=elapsed
        )

    def _parse_news_result(self, raw: Dict) -> Optional[Dict]:
        """解析资讯搜索结果"""
        try:
            items = (raw.get("data") or {}).get("data", raw.get("data") or {})
            if isinstance(items, dict):
                items = items.get("list", items.get("items", items.get("records", [])))
            if not isinstance(items, list):
                items = [items]

            news_list = []
            for item in items[:20]:
                if isinstance(item, dict):
                    news_list.append({
                        "title": item.get("title", ""),
                        "summary": item.get("summary", item.get("content", ""))[:200],
                        "source": item.get("source", ""),
                        "publish_time": item.get("publishTime", item.get("time", "")),
                        "url": item.get("url", ""),
                    })

            return {
                "total": len(news_list),
                "items": news_list,
                "summary": f"搜索到 {len(news_list)} 条相关资讯"
            }

        except Exception as e:
            logger.warning(f"解析资讯结果异常: {e}")
            return {"raw_data": raw}

    def fetch_stock_name(self, stock_code: str) -> str:
        """从腾讯数据源解析股票代码的真实中文名称"""
        code = stock_code.split('.')[0]
        market = 'sh' if code.startswith(('6', '9')) else 'sz'
        symbol = f"{market}{code}"
        url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        params = {"param": f"{symbol},day,,,1,qfq"}
        try:
            r = requests.get(url, params=params, timeout=5, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            })
            if r.status_code == 200:
                data = r.json()
                qt_data = data.get("data", {}).get(symbol, {}).get("qt", {}).get(symbol, [])
                if len(qt_data) > 1:
                    name = qt_data[1]
                    if name:
                        return name
        except Exception as e:
            logger.warning(f"Failed to fetch stock name from Tencent: {e}")
        return code

    # ================================================================
    # 综合能力: 个股全景概览 (妙想 + 现有系统)
    # ================================================================

    def get_stock_overview(self, stock_code: str) -> Dict:
        """
        个股全景概览 妙想查询 + 标记供现有系统补充

        返回妙想侧的基本面数据，调用方可自行追加:
        - K线技术指标 (本地计算)
        - 情绪分析 (股吧+LLM)
        - 回测结果

        Args:
            stock_code: 股票代码 (如 "600519")
        Returns:
            概览字典
        """
        result = {
            "stock_code": stock_code,
            "timestamp": datetime.now().isoformat(),
            "miaoxiang": {},
            "note": "本地技术指标/情绪分析请通过对应API端点补充",
        }

        if not self.is_available:
            result["miaoxiang"] = {"available": False, "message": "MX_APIKEY 未配置"}
            return result

        # 动态查询真实中文名以提高妙想大模型匹配准确度
        stock_name = self.fetch_stock_name(stock_code)
        logger.info(f"Resolved stock code {stock_code} to name: {stock_name}")

        queries = {
            "basic": f"{stock_name}最新价、涨跌幅、总市值、流通市值",
            "valuation": f"{stock_name}市盈率PE、市净率PB、净资产收益率ROE",
            "financial": f"{stock_name}近三期营业收入、净利润、毛利率、净利率、总资产周转率、权益乘数",
            "capital_flow": f"{stock_name}近期主力资金净流入、北向资金持仓变化",
        }

        for key, question in queries.items():
            try:
                r = self.query(question)
                result["miaoxiang"][key] = {
                    "available": r.success,
                    "question": question,
                    "data": r.data.get("tables", []) if r.success else None,
                    "error": r.error,
                }
            except Exception as e:
                result["miaoxiang"][key] = {"available": False, "error": str(e)}

        return result

    def close(self):
        """关闭连接"""
        try:
            self.session.close()
            logger.info(
                f"MiaoXiangClient closed | "
                f"Total calls: {sum(self._call_counts.values())}"
            )
        except Exception:
            pass


# ====== 便捷函数 ======

def get_miaoxiang_client(api_key: Optional[str] = None) -> MiaoXiangClient:
    """获取妙想客户端实例"""
    return MiaoXiangClient(api_key=api_key)


def quick_query(question: str) -> MiaoXiangResult:
    """一行代码快速查询"""
    client = MiaoXiangClient()
    return client.query(question)


__all__ = [
    'MiaoXiangClient',
    'MiaoXiangResult',
    'get_miaoxiang_client',
    'quick_query',
    'FREE_TIER_LIMITS',
]


# ====== 测试入口 ======
if __name__ == "__main__":
    print("=" * 70)
    print("  东方财富 妙想Skills API Client Test")
    print("=" * 70)

    client = MiaoXiangClient()

    if not client.is_available:
        print("\n MX_APIKEY 未设置")
        print("请在 .env 文件中添加: MX_APIKEY=你的密钥")
        print("获取地址: https://ai.eastmoney.com/mxClaw")
        print("\n以下展示接口是有效的，但需配置Key后才能实际调用。")
    else:
        # 测试: 金融数据查询
        print("\n[1/3] 测试金融数据查询...")
        result = client.query("东方财富最新价和PE")
        if result.success:
            print(f"  查询成功 ({result.elapsed_ms:.0f}ms)")
            for t in result.data.get("tables", []):
                print(f"  {t['title']}: {t['row_count']}条")
        else:
            print(f"  失败: {result.error}")

        # 测试: 智能选股
        print("\n[2/3] 测试智能选股...")
        result = client.screen_stocks("今天涨幅超过2%的股票", page_size=5)
        if result.success:
            print(f"  筛选到 {result.data.get('total', 0)} 只股票")
        else:
            print(f"  失败: {result.error}")

        # 测试: 资讯搜索
        print("\n[3/3] 测试资讯搜索...")
        result = client.search_news("立讯精密")
        if result.success:
            print(f"  搜索到 {result.data.get('total', 0)} 条资讯")
        else:
            print(f"  失败: {result.error}")

        # 用量统计
        print(f"\n用量统计: {json.dumps(client.get_usage_stats(), indent=2, ensure_ascii=False)}")

    client.close()
    print("\n" + "=" * 70)
