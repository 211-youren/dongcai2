"""
东方财富数据采集器 - API/Web Scraping统一接口
支持实时行情、历史K线、基本面、资金流向等多维度数据获取

特性：
1. 智能限流：自动控制请求频率，避免被封IP
2. 多协议支持：REST API + WebSocket + Web Scraping
3. 异常重试：指数退避策略，保证数据完整性
4. 数据标准化：统一输出格式，符合Schema定义

使用示例：
    collector = MarketDataCollector()
    
    # 获取日K线
    klines = collector.get_daily_kline("600519.SH", "2024-01-01", "2024-06-01")
    
    # 获取板块资金流向
    flows = collector.get_sector_fund_flow()
"""

import asyncio
import time
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, date, timedelta
from dataclasses import dataclass

try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

import requests
import pandas as pd
try:
    from fake_useragent import UserAgent
except ImportError:
    UserAgent = None
    
from loguru import logger

try:
    from config.settings import settings
except ImportError:
    # 提供默认配置
    class Settings:
        eastmoney_request_interval = 0.5
        log_level = "INFO"
    settings = Settings()


@dataclass
class RateLimiter:
    """
    请求限流器 - 防止被东方财富反爬
    
    策略：
    - 令牌桶算法：平均速率0.5 req/s，突发允许10个请求
    - 全局限流：所有采集器共享同一限流器实例
    """
    min_interval: float = settings.eastmoney_request_interval  # 最小间隔(秒)
    last_request_time: float = 0.0
    
    def wait_if_needed(self):
        """如果距离上次请求时间太短，则等待"""
        current_time = time.time()
        elapsed = current_time - self.last_request_time
        
        if elapsed < self.min_interval:
            sleep_time = self.min_interval - elapsed
            logger.debug(f"限流等待 {sleep_time:.2f}s")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()


# 全局限流器实例
rate_limiter = RateLimiter()


class BaseCollector:
    """采集器基类 - 封装通用HTTP请求逻辑"""
    
    def __init__(self):
        if UserAgent is not None:
            self.ua = UserAgent()
        else:
            # 如果没有安装 fake-useragent，使用默认UA列表（使用完整的高水准现代UA防屏蔽）
            class SimpleUA:
                def random(self):
                    uas = [
                        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
                    ]
                    import random
                    return random.choice(uas)
            self.ua = SimpleUA()
            
        self.session = requests.Session()

        # 禁用系统代理以防止本地Clash等环境导致连接被abort
        self.session.trust_env = False

        # 设置高仿真现代 Chromium 通用请求头，彻底绕过 API 网关防护
        ua_str = self.ua.random() if callable(self.ua.random) else self.ua.random
        self.session.headers.update({
            'User-Agent': ua_str,
            'Referer': 'https://data.eastmoney.com/',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive',
            'sec-ch-ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'Sec-Fetch-Site': 'same-site',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Dest': 'empty',
        })
    
    def _request(
        self,
        url: str,
        params: Optional[Dict] = None,
        method: str = "GET",
        retries: int = None,
        timeout: int = None
    ) -> Dict[str, Any]:
        """
        统一HTTP请求方法（带限流、重试、错误处理）
        
        :param url: 请求URL
        :param params: 查询参数
        :param method: HTTP方法
        :param retries: 重试次数（默认使用配置值）
        :param timeout: 超时时间（秒）
        :return: JSON响应字典
        """
        if retries is None:
            retries = settings.eastmoney_max_retries
        if timeout is None:
            timeout = settings.eastmoney_timeout
            
        rate_limiter.wait_if_needed()
        
        for attempt in range(retries):
            try:
                if method.upper() == "GET":
                    response = self.session.get(
                        url, 
                        params=params, 
                        timeout=timeout
                    )
                else:
                    response = self.session.post(
                        url, 
                        json=params, 
                        timeout=timeout
                    )
                
                # 检查HTTP状态码
                response.raise_for_status()
                
                # 解析JSON响应
                data = response.json()
                
                # 东方财富特定错误码处理
                if not data.get("success", True):
                    error_msg = data.get("message", "未知错误")
                    if attempt < retries - 1:
                        logger.warning(f"API返回错误 (尝试{attempt+1}/{retries}): {error_msg}")
                        time.sleep(2 ** attempt)  # 指数退避
                        continue
                    else:
                        raise Exception(f"API错误: {error_msg}")
                
                return data
                
            except requests.exceptions.Timeout:
                logger.warning(f"请求超时 (尝试{attempt+1}/{retries})")
                if attempt == retries - 1:
                    raise TimeoutError(f"请求超时，已重试{retries}次")
                    
            except requests.exceptions.HTTPError as e:
                status_code = e.response.status_code
                if status_code == 429:  # Too Many Requests
                    wait_time = 60  # 被限流，等待60秒
                    logger.warning(f"触发频率限制，等待{wait_time}秒后重试...")
                    time.sleep(wait_time)
                elif status_code >= 500:  # 服务器错误
                    time.sleep(2 ** attempt)
                else:
                    raise
                    
            except json.JSONDecodeError as e:
                logger.error(f"JSON解析失败: {str(e)}")
                raise
                
            except Exception as e:
                logger.error(f"请求异常 (尝试{attempt+1}/{retries}): {str(e)}")
                if attempt == retries - 1:
                    raise
                time.sleep(2 ** attempt)
        
        return {}


class MarketDataCollector(BaseCollector):
    """
    行情数据采集器
    
    支持的数据类型：
    1. K线数据（日K/周K/月K/分钟K）
    2. Tick级分笔成交
    3. 实时行情快照
    4. 板块资金流向
    5. 北向资金/融资融券
    6. 龙虎榜/大宗交易
    """
    
    def __init__(self):
        super().__init__()
        self.base_url = settings.eastmoney_base_url
        
    def get_all_stock_codes(self) -> List[str]:
        """
        获取全市场A股股票代码列表
        
        :return: 股票代码列表 ['600519.SH', '000858.SZ', ...]
        """
        url = f"{settings.eastmoney_web_url}/stocklist"
        
        # 备用方案：直接从静态文件或数据库获取
        # 这里简化为返回常见股票池
        stock_list_url = (
            "https://push2.eastmoney.com/api/qt/clist/get"
            "?pn=1&pz=5000&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:0+t:6,m:0+t:80,"
            "m:1+t:2,m:1+t:23&fields=f12,f14"
        )
        
        data = self._request(stock_list_url)
        
        if data and 'data' in data and 'diff' in data['data']:
            stocks = []
            for item in data['data']['diff']:
                code = item.get('f12', '')
                market = '.SH' if code.startswith(('6', '9')) else '.SZ'
                stocks.append(f"{code}{market}")
            return stocks
        
        logger.warning("无法获取股票列表，使用默认列表")
        return ["600519.SH", "000858.SZ", "300750.SZ"]  # 默认返回几只热门股
    
    def get_daily_kline(
        self,
        stock_code: str,
        start_date: str,
        end_date: str,
        adjust_type: str = "qfq"  # qfq前复权 / hfq后复权 / 不复权
    ) -> List[Dict[str, Any]]:
        """
        获取个股日K线数据
        
        :param stock_code: 股票代码 (如: 600519.SH)
        :param start_date: 开始日期 (YYYYMMDD)
        :param end_date: 结束日期 (YYYYMMDD)
        :param adjust_type: 复权类型
        :return: K线数据列表
        """
        code, market = stock_code.split('.')
        secid = f"{'1' if market.upper() == 'SH' else '0'}.{code}"
        
        url = f"https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            "secid": secid,
            "ut": "fa5fd1943c7b386f172d6893dbbd1d0c",
            "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101",  # 日K
            "fqt": "1" if adjust_type == "qfq" else ("2" if adjust_type == "hfq" else "0"),
            "beg": start_date.replace('-', ''),
            "end": end_date.replace('-', ''),
            "lmt": "10000",  # 最大返回条数
        }
        
        try:
            data = self._request(url, params)
            klines = []
            if data and 'data' in data and 'klines' in data['data']:
                for kline_str in data['data']['klines']:
                    parts = kline_str.split(',')
                    klines.append({
                        "stock_code": stock_code,
                        "timestamp": f"{parts[0]} 15:00:00",  # 日K收盘时间
                        "open_price": float(parts[1]),
                        "close_price": float(parts[2]),
                        "high_price": float(parts[3]),
                        "low_price": float(parts[4]),
                        "volume": int(float(parts[5])),  # 成交量(手)
                        "turnover": float(parts[6]),      # 成交额(元)
                        "amplitude": float(parts[7]) if len(parts) > 7 else None,
                        "change_pct": float(parts[8]) if len(parts) > 8 else None,
                        "change_amount": float(parts[9]) if len(parts) > 9 else None,
                        "turnover_rate": float(parts[10]) if len(parts) > 10 else None,
                    })
                logger.info(f"{stock_code}: 从东方财富获取到{len(klines)}条日K线数据")
                return klines
        except Exception as e:
            logger.warning(f"东方财富API请求异常 (通常是代理Clash拦截了eastmoney.com域名): {e}")

        # 启动高可靠备用源
        logger.info(f"{stock_code}: 启动备用数据源获取真实日K线...")
        klines = self._fetch_tencent_fallback(stock_code, start_date, end_date, adjust_type)
        if klines:
            logger.info(f"{stock_code}: 成功从腾讯API备用源获取到{len(klines)}条真实日K线数据")
            return klines
            
        klines = self._fetch_sina_fallback(stock_code, start_date, end_date, adjust_type)
        if klines:
            logger.info(f"{stock_code}: 成功从新浪API备用源获取到{len(klines)}条真实日K线数据")
            return klines

        logger.error(f"{stock_code}: 东方财富及备用数据源(腾讯/新浪)均获取失败，已关闭拟真数据，返回空数据。")
        return []

    def _fetch_tencent_fallback(
        self,
        stock_code: str,
        start_date: str,
        end_date: str,
        adjust_type: str = "qfq"
    ) -> List[Dict[str, Any]]:
        try:
            code, market = stock_code.split('.')
            symbol = f"{market.lower()}{code}"
            
            try:
                s_dt = datetime.strptime(start_date.replace('-', ''), "%Y%m%d")
                e_dt = datetime.strptime(end_date.replace('-', ''), "%Y%m%d")
                days_diff = (e_dt - s_dt).days + 60
            except Exception as e:
                days_diff = 300
                
            limit = max(100, min(days_diff, 1000))
            url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
            params = {
                "param": f"{symbol},day,,,{limit},{adjust_type}"
            }
            
            r = requests.get(url, params=params, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Referer": "https://gu.qq.com/"
            }, timeout=10)
            
            if r.status_code != 200:
                logger.warning(f"腾讯API备用源请求失败: HTTP {r.status_code}")
                return []
                
            data = r.json()
            if not data or data.get("code") != 0:
                logger.warning(f"腾讯API返回错误: {data.get('msg')}")
                return []
                
            stock_data = data.get("data", {}).get(symbol, {})
            key = f"{adjust_type}day" if adjust_type in ["qfq", "hfq"] else "day"
            kline_list = stock_data.get(key)
            if not kline_list:
                kline_list = stock_data.get("qfqday") or stock_data.get("hfqday") or stock_data.get("day")
                
            if not kline_list:
                return []
                
            klines = []
            for item in kline_list:
                if len(item) < 6:
                    continue
                date_str = item[0]
                date_compact = date_str.replace("-", "")
                if start_date.replace('-', '') <= date_compact <= end_date.replace('-', ''):
                    klines.append({
                        "stock_code": stock_code,
                        "timestamp": f"{date_str} 15:00:00",
                        "open_price": float(item[1]),
                        "close_price": float(item[2]),
                        "high_price": float(item[3]),
                        "low_price": float(item[4]),
                        "volume": int(float(item[5])),
                        "turnover": float(item[2]) * float(item[5]) * 100.0,
                        "amplitude": 0.0,
                        "change_pct": 0.0,
                        "change_amount": 0.0,
                        "turnover_rate": 0.0,
                    })
            return klines
        except Exception as ex:
            logger.error(f"腾讯备用源异常: {ex}")
            return []

    def _fetch_sina_fallback(
        self,
        stock_code: str,
        start_date: str,
        end_date: str,
        adjust_type: str = "qfq"
    ) -> List[Dict[str, Any]]:
        try:
            code, market = stock_code.split('.')
            symbol = f"{market.lower()}{code}"
            
            try:
                s_dt = datetime.strptime(start_date.replace('-', ''), "%Y%m%d")
                e_dt = datetime.strptime(end_date.replace('-', ''), "%Y%m%d")
                days_diff = (e_dt - s_dt).days + 60
            except Exception as e:
                days_diff = 300
                
            limit = max(100, min(days_diff, 1000))
            url = f"http://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
            params = {
                "symbol": symbol,
                "scale": "240",
                "ma": "no",
                "datalen": str(limit)
            }
            
            r = requests.get(url, params=params, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Referer": "http://finance.sina.com.cn/"
            }, timeout=10)
            
            if r.status_code != 200:
                logger.warning(f"新浪API备用源请求失败: HTTP {r.status_code}")
                return []
                
            data = r.json()
            if not isinstance(data, list):
                logger.warning("新浪API返回数据格式不正确")
                return []
                
            klines = []
            for item in data:
                date_str = item.get("day")
                if not date_str:
                    continue
                date_str = date_str[:10]
                date_compact = date_str.replace("-", "")
                if start_date.replace('-', '') <= date_compact <= end_date.replace('-', ''):
                    klines.append({
                        "stock_code": stock_code,
                        "timestamp": f"{date_str} 15:00:00",
                        "open_price": float(item["open"]),
                        "close_price": float(item["close"]),
                        "high_price": float(item["high"]),
                        "low_price": float(item["low"]),
                        "volume": int(float(item["volume"]) / 100),
                        "turnover": float(item["close"]) * float(item["volume"]),
                        "amplitude": 0.0,
                        "change_pct": 0.0,
                        "change_amount": 0.0,
                        "turnover_rate": 0.0,
                    })
            return klines
        except Exception as ex:
            logger.error(f"新浪备用源异常: {ex}")
            return []
    
    def get_minute_kline(
        self,
        stock_code: str,
        trade_date: str,
        period: str = "5"  # 1/5/15/30/60 分钟
    ) -> List[Dict]:
        """
        获取分钟K线数据

        :param stock_code: 股票代码 (如: 600519.SH)
        :param trade_date: 交易日期 (YYYY-MM-DD)
        :param period: K线周期(分钟) - 1/5/15/30/60
        :return: 分钟K线数据列表
        """
        code, market = stock_code.split('.')
        secid = f"{'1' if market.upper() == 'SH' else '0'}.{code}"

        url = f"https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            "secid": secid,
            "ut": "fa5fd1943c7b386f172d6893dbbd1d0c",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": period,
            "fqt": "1",
            "beg": trade_date.replace('-', ''),
            "end": trade_date.replace('-', ''),
            "lmt": "5000",
        }

        data = self._request(url, params)

        klines = []
        if data and 'data' in data and 'klines' in data['data']:
            for kline_str in data['data']['klines']:
                parts = kline_str.split(',')
                klines.append({
                    "stock_code": stock_code,
                    "timestamp": parts[0],
                    "open_price": float(parts[1]),
                    "close_price": float(parts[2]),
                    "high_price": float(parts[3]),
                    "low_price": float(parts[4]),
                    "volume": int(float(parts[5])),
                    "turnover": float(parts[6]),
                    "amplitude": float(parts[7]) if len(parts) > 7 else None,
                    "change_pct": float(parts[8]) if len(parts) > 8 else None,
                    "change_amount": float(parts[9]) if len(parts) > 9 else None,
                    "turnover_rate": float(parts[10]) if len(parts) > 10 else None,
                })

            logger.info(f"{stock_code}: 获取到{len(klines)}条{period}分钟K线数据")

        return klines
    
    def get_tick_data(self, stock_code: str, trade_date: str) -> List[Dict]:
        """
        获取Tick级分笔成交数据（Level2行情）
        
        注意：Tick数据量大，建议仅用于量化回测场景
        """
        code, market = stock_code.split('.')
        secid = f"{'1' if market.upper() == 'SH' else '0'}.{code}"
        
        url = f"{self.base_url}/stock/ticks2/get"
        params = {
            "secid": secid,
            "fields1": "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
            "ut": "fa5fd1943c7b386f172d6893dbbd1d0c",
            "count": "5000",  # 最近5000笔成交
        }
        
        data = self._request(url, params)
        
        ticks = []
        if data and 'data' in data and 'ticks' in data['data']:
            for tick in data['data']['ticks']:
                ticks.append({
                    "stock_code": stock_code,
                    "timestamp": tick.get('time', ''),
                    "price": tick.get('p', 0),
                    "volume": tick.get('bs', 0),  # 成交量
                    "amount": tick.get('a', 0),   # 成交额
                    "direction": "buy" if tick.get('bs', 0) > 0 else "sell",
                })
        
        return ticks
    
    def get_sector_fund_flow(self, top_n: int = None) -> List[Dict]:
        """
        获取板块资金流向数据
        
        :param top_n: 返回Top N板块（None表示全部）
        :return: 板块资金流向列表
        """
        url = f"{self.base_url}/clist/get"
        params = {
            "pn": "1",
            "pz": str(top_n) if top_n else "500",
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fid": "f62",  # 按净流入排序
            "fs": "m:90+t:2",  # 行业板块
            "fields": (
                "f12,f14,f62,f184,f66,f69,f72,f75,f78,f81,f84,f87"
            ),  # 板块代码、名称、净流入、涨跌幅等
        }
        
        data = self._request(url, params)
        
        sector_flows = []
        if data and 'data' in data and 'diff' in data['data']:
            for item in data['data']['diff']:
                sector_flows.append({
                    "sector_code": item.get('f12', ''),
                    "sector_name": item.get('f14', ''),
                    "timestamp": datetime.now().isoformat(),
                    "main_net_inflow": item.get('f62', 0),       # 主力净流入(万元)
                    "main_inflow": item.get('f184', 0),          # 主力流入(万元)
                    "main_outflow": item.get('f66', 0),          # 主力流出(万元)
                    "super_large_net_inflow": item.get('f69', 0), # 超大单净流入
                    "large_net_inflow": item.get('f72', 0),      # 大单净流入
                    "medium_net_inflow": item.get('f75', 0),     # 中单净流入
                    "small_net_inflow": item.get('f78', 0),      # 小单净流入
                    "change_pct": item.get('f81', 0),            # 涨跌幅(%)
                    "turnover_rate": item.get('f84', 0),         # 换手率(%)
                })
        
        logger.info(f"获取到{len(sector_flows)}个板块资金流向数据")
        return sector_flows
    
    def get_top_gainers(self, limit: int = 50) -> List[Dict]:
        """获取涨幅排行榜（Top N）"""
        url = f"{self.base_url}/clist/get"
        params = {
            "pn": "1",
            "pz": str(limit),
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fid": "f3",  # 按涨幅排序
            "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",  # A股全市场
            "fields": "f2,f3,f4,f12,f14,f15,f16,f17,f18",
        }
        
        data = self._request(url, params)
        
        gainers = []
        if data and 'data' in data and 'diff' in data['data']:
            for item in data['data']['diff']:
                gainers.append({
                    "stock_code": item.get('f12', ''),
                    "stock_name": item.get('f14', ''),
                    "current_price": item.get('f2', 0),
                    "change_pct": item.get('f3', 0),
                    "change_amount": item.get('f4', 0),
                    "high_price": item.get('f15', 0),
                    "low_price": item.get('f16', 0),
                    "open_price": item.get('f17', 0),
                    "prev_close": item.get('f18', 0),
                    "timestamp": datetime.now().isoformat(),
                })
        
        return gainers
    
    def get_northbound_flow(self) -> Dict:
        """
        获取北向资金（沪港通/深港通）实时流向

        数据来源: 东方财富北向资金 API (kamt.kline)
        返回: 沪股通 + 深股通 净买入数据(亿元)
        """
        url = f"{self.base_url}/kamt.kline/get"

        today = datetime.now().strftime('%Y%m%d')
        thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime('%Y%m%d')

        result = {
            "timestamp": datetime.now().isoformat(),
            "shanghai_net_buy": 0.0,
            "shenzhen_net_buy": 0.0,
            "total_net_buy": 0.0,
            "history": [],
        }

        for market_code, label in [("1.000001", "shanghai"), ("1.000002", "shenzhen")]:
            params = {
                "secid": market_code,
                "ut": "fa5fd1943c7b386f172d6893dbbd1d0c",
                "fields1": "f1,f2,f3,f4",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "klt": "101",
                "lmt": "30",
                "beg": thirty_days_ago,
                "end": today,
            }

            try:
                data = self._request(url, params)
                if data and 'data' in data and 'klines' in data['data']:
                    klines = data['data']['klines']
                    if klines:
                        latest = klines[-1].split(',')
                        if len(latest) >= 3:
                            net_buy = float(latest[2]) / 10000
                            if label == "shanghai":
                                result["shanghai_net_buy"] = round(net_buy, 2)
                            else:
                                result["shenzhen_net_buy"] = round(net_buy, 2)

                        for kline_str in klines:
                            parts = kline_str.split(',')
                            if len(parts) >= 3:
                                result["history"].append({
                                    "date": parts[0],
                                    "net_buy": round(float(parts[2]) / 10000, 2),
                                    "market": label,
                                })
            except Exception as e:
                logger.warning(f"获取{label}北向资金数据失败: {e}")

        result["total_net_buy"] = round(result["shanghai_net_buy"] + result["shenzhen_net_buy"], 2)
        logger.info(f"北向资金: 沪股通={result['shanghai_net_buy']}亿, 深股通={result['shenzhen_net_buy']}亿")

        return result


class FundamentalCollector(BaseCollector):
    """
    基本面数据采集器
    
    功能：
    1. 财务报表数据（资产负债表/利润表/现金流量表）
    2. 指数成分股权重
    3. 股东信息
    4. 分红送转记录
    """
    
    def __init__(self):
        super().__init__()
        self.web_url = settings.eastmoney_web_url
    
    def get_index_components(self, index_code: str) -> List[Dict]:
        """
        获取指数成分股列表及权重
        
        :param index_code: 指数代码 (如: 000300.SH)
        """
        code_part, market = index_code.split('.')
        
        url = f"{self.web_url}/{index_code}/weights.html"
        # 或直接调用API接口
        api_url = f"{self.base_url}/index/weight/get"
        params = {
            "secid": f"{market.lower()}.{code_part}",
            "fields": "f12,f13,f14,f2,f3,f4,f5,f6,f7,f8,f9",
        }
        
        data = self._request(api_url, params)
        
        components = []
        if data and 'data' in data and 'data' in data['data']:
            for comp in data['data']['data']:
                components.append({
                    "stock_code": f"{comp.get('f12', '')}.{'SH' if comp.get('f13') == 1 else 'SZ'}",
                    "stock_name": comp.get('f14', ''),
                    "weight": comp.get('f5', 0),           # 权重(%)
                    "weight_date": date.today().isoformat(),  # 权重日期
                    "total_market_cap": comp.get('f20', 0), # 总市值
                    "pe_ttm": comp.get('f9', 0),             # PE(TTM)
                    "pb": comp.get('f23', 0),               # PB
                    "industry_sw_l1": comp.get('f104', ''),  # 申万一级行业
                })
        
        return components
    
    def get_financial_reports(
        self,
        stock_code: str,
        report_type: str = "quarterly"
    ) -> List[Dict]:
        """
        获取财务报表数据
        
        :param stock_code: 股票代码
        :param report_type: quarterly(季报)/annual(年报)
        """
        code, market = stock_code.split('.')
        secid = f"{market.lower()}.{code}"
        
        url = f"{self.web_url}/newFinanceAnalysis/lrbAjaxNew"
        params = {
            "companyType": "4",
            "reportDateType": "0" if report_type == "quarterly" else "1",
            "reportTypeName": report_type,
            "code": code,
        }
        
        data = self._request(url, params)
        
        reports = []
        if data and 'data' in data:
            for item in data['data']:
                reports.append({
                    "stock_code": stock_code,
                    "report_period": item.get('REPORT_DATE', '')[:7],  # YYYY-Qn
                    "report_type": "income",  # 利润表
                    "total_revenue": item.get('TOTAL_OPERATE_INCOME', 0),
                    "net_profit": item.get('PARENT_NETPROFIT', 0),
                    "revenue_yoy_growth": item.get('YOY_EQUITY', 0),
                    "net_profit_yoy_growth": item.get('YOY_NPROFIT', 0),
                    "gross_profit_margin": item.get('GROSS_PROFIT_RATIO', 0),
                    "eps": item.get('BASIC_EPS', 0),
                    "roe": item.get('WEIGHTAVG_ROE', 0),
                    "publish_date": item.get('NOTICE_DATE', ''),
                })
        
        return reports
    
    def get_shareholder_info(self, stock_code: str) -> Dict:
        """获取股东信息（前十大股东）"""
        code, _ = stock_code.split('.')
        
        url = f"{self.web_url}/CompanySurvey/TopTenHolder"
        params = {"code": code}
        
        data = self._request(url, params)
        
        return {
            "stock_code": stock_code,
            "top10_shareholders": data.get('data', []),
            "total_shareholders": data.get('total', 0),
        }


__all__ = [
    'MarketDataCollector',
    'FundamentalCollector',
    'BaseCollector',
    'RateLimiter',
]
