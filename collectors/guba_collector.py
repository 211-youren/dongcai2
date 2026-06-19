"""
东方财富股吧（Guba）数据采集器 v5.0 (Hybrid混合版)
==============================================

功能特性:
- 智能双模式：JSON API (优先) + HTML解析 (备选)
- 稳定可靠：修复所有已知的解析bug
- 高性能：使用lxml + 正则表达式
- Pydantic Schema校验

数据源:
  - JSON API: https://guba.eastmoney.com/interface/getter/meishengapi.ashx (如果可用)
  - HTML: https://guba.eastmoney.com/list,{code},f.html (稳定备选)

使用方式:
    from collectors.guba_collector import GubaCollector, quick_collect
    
    collector = GubaCollector()
    result = collector.collect_posts("600519", pages=3)
    collector.close()
"""

import re
import time
import random
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

try:
    from lxml import html as lxml_html
    LXML_AVAILABLE = True
except ImportError:
    LXML_AVAILABLE = False
    lxml_html = None

import requests
from loguru import logger

from schemas.guba_schema import (
    GubaPost,
    GubaPostList,
)


class GubaCollector:
    """
    东方财富股吧专用采集器 v5.0 (Hybrid混合版)

    核心特性:
    - 双模式：JSON API + HTML解析
    - 自动降级：API不可用时自动切换到HTML
    - 稳定可靠：修复所有已知bug
    """

    # ====== 数据源配置 ======
    JSON_API_BASE = "https://guba.eastmoney.com/interface/getter/meishengapi.ashx"
    HTML_LIST_URL_TEMPLATE = "https://guba.eastmoney.com/list,{code},f.html"

    # 移动端UA（防止反爬拦截）
    MOBILE_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Referer': 'https://guba.eastmoney.com/',
        'X-Requested-With': 'XMLHttpRequest',
    }

    # PC端UA（用于HTML解析）
    PC_HEADERS = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Referer': 'https://guba.eastmoney.com/',
    }

    def __init__(self, prefer_json: bool = True):
        """
        初始化采集器

        Args:
            prefer_json: 是否优先使用JSON API（默认True）
        """
        self.prefer_json = prefer_json
        self.session = requests.Session()
        self.session.headers.update(self.PC_HEADERS)

        # 统计信息
        self.stats = {
            'total_requests': 0,
            'success_count': 0,
            'fail_count': 0,
            'posts_collected': 0,
            'start_time': datetime.now(),
            'mode_used': '',
            'json_api_available': False,
        }

        logger.info("GubaCollector v5.0 initialized | Mode: Hybrid")

    def _request_url(self, url: str, use_mobile_ua: bool = False) -> Optional[str]:
        """
        请求URL并返回原始文本

        Args:
            url: 完整的URL
            use_mobile_ua: 是否使用移动端UA
        Returns:
            响应文本，失败返回None
        """
        self.stats['total_requests'] += 1

        try:
            # 智能延迟（防止被封）
            delay = random.uniform(0.8, 2.0)
            time.sleep(delay)

            # 选择headers
            headers = self.MOBILE_HEADERS if use_mobile_ua else self.PC_HEADERS

            logger.debug(f"Requesting: {url}")

            response = self.session.get(
                url=url,
                headers=headers,
                timeout=20,
                allow_redirects=True
            )

            response.raise_for_status()
            response.encoding = response.apparent_encoding or 'utf-8'

            self.stats['success_count'] += 1

            return response.text

        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {e}")
            self.stats['fail_count'] += 1
            return None

    def _check_json_api_available(self) -> bool:
        """检查JSON API是否可用"""
        test_url = f"{self.JSON_API_BASE}?action=getbalist&code=600519&page=1&num=1"

        try:
            response = self.session.get(
                test_url,
                headers=self.MOBILE_HEADERS,
                timeout=10
            )

            if response.status_code == 200:
                data = response.json()
                if data and isinstance(data, dict):
                    self.stats['json_api_available'] = True
                    return True
        except Exception:
            pass

        self.stats['json_api_available'] = False
        return False

    def _parse_time(self, time_str: str) -> datetime:
        """解析时间字符串"""
        now = datetime.now()

        if not time_str or not time_str.strip():
            return now

        time_str = time_str.strip()

        # 相对时间模式
        relative_patterns = [
            (r'^(\d+)分钟前$', lambda m: now - timedelta(minutes=int(m.group(1)))),
            (r'^(\d+)小时前$', lambda m: now - timedelta(hours=int(m.group(1)))),
            (r'^(\d+)天前$', lambda m: now - timedelta(days=int(m.group(1)))),
            (r'^今天\s+(\d{1,2}):(\d{2})$',
             lambda m: now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)),
            (r'^昨天\s+(\d{1,2}):(\d{2})$',
             lambda m: (now - timedelta(days=1)).replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)),
        ]

        for pattern, handler in relative_patterns:
            match = re.match(pattern, time_str)
            if match:
                try:
                    return handler(match)
                except Exception:
                    continue

        # 绝对时间格式
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%m-%d %H:%M",
            "%Y/%m/%d %H:%M:%S",
        ]

        for fmt in formats:
            try:
                parsed = datetime.strptime(time_str, fmt)
                if "%Y" not in fmt:
                    parsed = parsed.replace(year=now.year)
                    if parsed > now:
                        parsed = parsed.replace(year=now.year - 1)
                return parsed
            except ValueError:
                continue

        logger.debug(f"Time parse failed: '{time_str}'")
        return now

    @staticmethod
    def _safe_int(value, default: int = 0) -> int:
        """安全转换为整数"""
        if value is None:
            return default

        try:
            if isinstance(value, (int, float)):
                return int(value)

            text = str(value).strip().replace(',', '').replace(' ', '')

            multiplier = 1
            if '万' in text:
                multiplier = 10000
            elif 'k' in text.lower():
                multiplier = 1000

            num = float(re.sub(r'[^\d.]', '', text))
            return int(num * multiplier)

        except (ValueError, TypeError):
            return default

    def collect_posts(
        self,
        stock_code: str,
        pages: int = 1,
        page_size: int = 20
    ) -> GubaPostList:
        """
        采集指定股票的股吧帖子

        Args:
            stock_code: 股票代码（如 "600519"）
            pages: 采集页数（默认1页）
            page_size: 每页数量（默认20条）
        Returns:
            GubaPostList 对象
        """
        start_time = time.time()

        # 规范化股票代码
        normalized_code = stock_code.strip().upper().replace('.SH', '').replace('.SZ', '').replace('.BJ', '')

        logger.info(f"Starting collection | Stock: {normalized_code} | Pages: {pages} | PageSize: {page_size}")

        all_posts: List[GubaPost] = []
        current_page = 1
        has_more = True

        # 尝试JSON API（如果启用且可用）
        use_json_mode = False
        if self.prefer_json and self._check_json_api_available():
            use_json_mode = True
            logger.info("JSON API available, using JSON mode")
            self.stats['mode_used'] = 'JSON_API'
        else:
            logger.info("JSON API unavailable, using HTML mode")
            self.stats['mode_used'] = 'HTML_PARSE'

        for page in range(1, pages + 1):
            if use_json_mode:
                # JSON模式
                url = f"{self.JSON_API_BASE}?action=getbalist&code={normalized_code}&page={page}&num={page_size}"
                raw_data = self._request_json(url)

                if not raw_data:
                    logger.warning(f"Page {page} JSON fetch failed, stopping")
                    has_more = False
                    break

                posts_on_page = self._extract_posts_from_json(raw_data, normalized_code)

            else:
                # HTML模式
                url = self.HTML_LIST_URL_TEMPLATE.format(code=normalized_code)
                full_url = f"{url}?p={page}&sortType=1"

                logger.info(f"Fetching page {page}/{pages} (HTML mode)...")
                html_content = self._request_url(full_url)

                if not html_content:
                    logger.warning(f"Page {page} HTML fetch failed, stopping")
                    has_more = False
                    break

                posts_on_page = self._extract_posts_from_html(html_content, normalized_code, page)

            if not posts_on_page:
                logger.warning(f"Page {page} no valid data, stopping")
                has_more = False
                break

            all_posts.extend(posts_on_page)
            current_page = page

            # 如果返回数据不足，可能没有更多了
            if len(posts_on_page) < page_size * 0.7:
                has_more = False

        # 计算耗时
        crawl_duration_ms = (time.time() - start_time) * 1000
        total_posts = len(all_posts)

        # 更新统计
        self.stats['posts_collected'] += total_posts

        # 构建结果对象
        result = GubaPostList(
            stock_code=normalized_code,
            page=current_page,
            page_size=page_size,
            total_count=total_posts,
            has_more=has_more,
            posts=all_posts,
            crawl_duration_ms=crawl_duration_ms
        )

        logger.info(
            f"Collection complete | Total: {total_posts} | "
            f"Duration: {crawl_duration_ms:.0f}ms | "
            f"Mode: {self.stats['mode_used']}"
        )

        return result

    def _request_json(self, url: str) -> Optional[Dict]:
        """请求JSON API"""
        text = self._request_url(url, use_mobile_ua=True)

        if not text:
            return None

        try:
            data = json.loads(text)
            return data
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse failed: {e}")
            return None

    def _extract_posts_from_json(self, raw_data: Dict, stock_code: str) -> List[GubaPost]:
        """从JSON响应中提取帖子列表"""
        posts = []

        if not raw_data:
            return posts

        # 尝试多种路径提取帖子列表
        post_list = None
        possible_keys = ['re', 'data', 'postlist', 'list', 'articles', 'items']

        for key in possible_keys:
            if key in raw_data:
                value = raw_data[key]
                if isinstance(value, list) and len(value) > 0:
                    post_list = value
                    break
                elif isinstance(value, dict):
                    for sub_key in ['list', 'items', 'posts', 're']:
                        if sub_key in value and isinstance(value[sub_key], list):
                            post_list = value[sub_key]
                            break
                    if post_list:
                        break

        if not post_list and isinstance(raw_data, list):
            post_list = raw_data

        if not post_list:
            logger.debug(f"No posts found, keys: {list(raw_data.keys())[:10]}")
            return posts

        # 解析每条帖子
        for item in post_list[:50]:
            try:
                post = self._build_post_from_dict(item, stock_code)
                if post:
                    posts.append(post)
            except Exception as e:
                logger.debug(f"Parse post failed: {e}")
                continue

        return posts

    def _extract_posts_from_html(self, html_content: str, stock_code: str, page: int) -> List[GubaPost]:
        """
        从HTML内容中提取帖子列表（基于真实HTML结构分析）

        东方财富股吧真实结构（2026年验证）：
        - React SPA应用
        - 帖子链接：<a data-postid="xxx" href="/news,{code},{postid}.html">title</a>
        - 使用 data-postid 属性存储ID
        """
        posts = []

        if not LXML_AVAILABLE:
            logger.error("lxml not installed. Run: pip install lxml")
            return self._extract_posts_by_regex(html_content, stock_code)

        try:
            # 使用lxml解析HTML
            tree = lxml_html.fromstring(html_content)

            # 方法1：查找所有带有 data-postid 属性的链接（最准确）
            post_links = tree.cssselect('a[data-postid]')

            if post_links:
                logger.debug(f"Found {len(post_links)} post links (data-postid)")

                for link in post_links[:50]:
                    try:
                        post = self._parse_post_link_element(link, stock_code)
                        if post:
                            posts.append(post)
                    except Exception as e:
                        logger.debug(f"Parse link element failed: {e}")
                        continue

                if posts:
                    logger.info(f"Extracted {len(posts)} posts (data-postid mode)")
                    return posts

            # 方法2：查找 /news, 格式的链接
            news_links = tree.cssselect('a[href*="/news,"]')

            if news_links:
                logger.debug(f"Found {len(news_links)} /news, links")

                for link in news_links[:50]:
                    try:
                        post = self._parse_post_link_element(link, stock_code)
                        if post and post.post_id not in [p.post_id for p in posts]:
                            posts.append(post)
                    except Exception as e:
                        continue

                if posts:
                    return posts

            # 方法3：使用正则表达式提取（保底方案）
            logger.debug("DOM parsing insufficient, using regex...")
            posts = self._extract_posts_by_regex(html_content, stock_code)

            return posts

        except Exception as e:
            logger.error(f"HTML parse error: {e}")
            return self._extract_posts_by_regex(html_content, stock_code)

    def _parse_post_link_element(self, element, stock_code: str) -> Optional[GubaPost]:
        """解析帖子链接元素"""
        try:
            # 提取帖子ID（优先从data-postid属性）
            post_id = element.get('data-postid', '')

            # 如果没有data-postid，从URL提取
            if not post_id:
                href = element.get('href', '')
                id_match = re.search(r'/news,[^,]+,(\d+)\.html', href)
                if id_match:
                    post_id = id_match.group(1)
                else:
                    return None

            # 提取标题
            title = element.text_content().strip()

            # 清理标题（移除多余空白）
            title = re.sub(r'\s+', ' ', title).strip()

            if len(title) < 3 or len(title) > 200:
                return None

            # 过滤掉明显不是帖子的内容
            skip_keywords = ['更多', '查看', '详情', '点击', '登录', '注册', '首页']
            if any(kw in title for kw in skip_keywords):
                return None

            # 提取URL
            href = element.get('href', '')
            source_url = href if href.startswith('http') else f"https://guba.eastmoney.com{href}"

            # 尝试从父元素获取更多信息（作者、时间、阅读数等）
            parent = element.getparent()
            author = 'Anonymous'
            publish_time = datetime.now()
            read_count = 0
            comment_count = 0
            like_count = 0

            if parent is not None:
                # 查找作者信息
                author_elems = parent.cssselect('[class*="author"], [class*="user"], [class*="nickname"]')
                if author_elems:
                    author = author_elems[0].text_content().strip()[:50]

                # 查找时间信息
                time_elems = parent.cssselect('[class*="time"], [class*="date"], span.when')
                if time_elems:
                    time_str = time_elems[0].text_content().strip()
                    publish_time = self._parse_time(time_str)

                # 查找阅读数
                read_elems = parent.cssselect('[class*="read"], [class*="view"], [class*="click"]')
                if read_elems:
                    read_count = self._safe_int(read_elems[0].text_content())

                # 查找评论数
                comment_elems = parent.cssselect('[class*="comment"], [class*="reply"], [class*="talk"]')
                if comment_elems:
                    comment_count = self._safe_int(comment_elems[0].text_content())

                # 查找点赞数
                like_elems = parent.cssselect('[class*="like"], [class*="thumbs"], [class*="good"]')
                if like_elems:
                    like_count = self._safe_int(like_elems[0].text_content())

            # 创建GubaPost对象
            post = GubaPost(
                post_id=post_id,
                stock_code=stock_code,
                title=title,
                author=author,
                publish_time=publish_time,
                read_count=read_count,
                comment_count=comment_count,
                like_count=like_count,
                dislike_count=0,
                source_url=source_url
            )

            return post

        except Exception as e:
            logger.debug(f"Parse post link failed: {e}")
            return None

    def _extract_posts_by_regex(self, html_content: str, stock_code: str) -> List[GubaPost]:
        """
        使用正则表达式从HTML中提取帖子（最稳定的方式）

        这是最终的保底方案，不依赖任何DOM结构
        """
        posts = []

        try:
            # 正则模式：匹配帖子链接
            pattern = re.compile(
                r'<a[^>]+href=["\'](?:https?://)?(?:www\.)?guba\.eastmoney\.com/(?:news,[^,]+,)?(\d+)[^"\']*["\'][^>]*>([^<]+)</a>',
                re.IGNORECASE | re.DOTALL
            )

            matches = pattern.findall(html_content)

            if matches:
                logger.debug(f"Regex found {len(matches)} potential post links")

                for post_id, title in matches[:50]:
                    try:
                        title = title.strip()

                        if len(title) < 3:
                            continue

                        title = title[:200]

                        post = GubaPost(
                            post_id=post_id,
                            stock_code=stock_code,
                            title=title,
                            author='Anonymous',
                            publish_time=datetime.now(),
                            read_count=0,
                            comment_count=0,
                            like_count=0,
                            dislike_count=0,
                            source_url=f"https://guba.eastmoney.com/news,dfcf,{post_id}.html"
                        )

                        posts.append(post)

                    except Exception as e:
                        logger.debug(f"Build post failed: {e}")
                        continue

            return posts

        except Exception as e:
            logger.error(f"Regex extract failed: {e}")
            return posts

    def _build_post_from_dict(self, item: Dict, stock_code: str) -> Optional[GubaPost]:
        """从字典构建GubaPost对象"""
        if not item or not isinstance(item, dict):
            return None

        try:
            title = (
                item.get('title') or
                item.get('Title') or
                item.get('subject') or
                item.get('content') or
                ''
            ).strip()

            if len(title) < 3:
                return None

            title = title[:200]

            post_id = str(item.get('post_id') or item.get('PostID') or
                         item.get('id') or item.get('newsid') or
                         f"{int(time.time()*1000)}_{random.randint(1000,9999)}")

            author = (
                str(item.get('author') or item.get('Author') or
                     item.get('nickname') or item.get('user_name') or
                     'Anonymous')
            ).strip()[:50]

            time_str = str(item.get('publish_time') or item.get('PublishTime') or
                          item.get('created_at') or item.get('posttime') or
                          item.get('datetime') or item.get('time') or '')
            publish_time = self._parse_time(time_str)

            read_count = self._safe_int(item.get('read_count') or item.get('ReadCount') or
                                       item.get('views') or item.get('clicks'))

            comment_count = self._safe_int(item.get('comment_count') or item.get('CommentCount') or
                                          item.get('comments') or item.get('replys'))

            like_count = self._safe_int(item.get('like_count') or item.get('LikeCount') or
                                      item.get('likes') or item.get('thumbs_up'))

            dislike_count = self._safe_int(item.get('dislike_count') or item.get('DislikeCount'))

            source_url = (
                item.get('url') or item.get('source_url') or item.get('link') or
                f"https://guba.eastmoney.com/news,dfcf,{post_id}.html"
            )

            post = GubaPost(
                post_id=post_id,
                stock_code=stock_code,
                title=title,
                author=author,
                publish_time=publish_time,
                read_count=read_count,
                comment_count=comment_count,
                like_count=like_count,
                dislike_count=dislike_count,
                source_url=source_url
            )

            return post

        except Exception as e:
            logger.debug(f"Build post from dict failed: {e}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        duration = (datetime.now() - self.stats['start_time']).total_seconds()

        return {
            **self.stats,
            'duration_seconds': round(duration, 2),
            'posts_per_second': round(self.stats['posts_collected'] / max(duration, 0.001), 2),
            'success_rate': round(self.stats['success_count'] / max(self.stats['total_requests'], 1), 4)
        }

    def close(self):
        """关闭连接"""
        try:
            self.session.close()
            logger.info("GubaCollector v5.0 closed")
        except Exception as e:
            logger.warning(f"Close session error: {e}")


# ====== 便捷函数 ======

def quick_collect(stock_code: str, pages: int = 3, output_format: str = "json") -> Any:
    """
    快速采集函数（一行代码调用）

    Args:
        stock_code: 股票代码
        pages: 页数
        output_format: 输出格式 (json/dataframe/dict/object)
    Returns:
        采集结果
    """
    collector = GubaCollector()

    try:
        result = collector.collect_posts(stock_code, pages=pages)

        if output_format == "json":
            return result.json(indent=2, ensure_ascii=False)
        elif output_format == "dataframe":
            return result.to_dataframe()
        elif output_format == "dict":
            return result.dict()
        else:
            return result
    finally:
        collector.close()


# ====== 兼容性别名 ======
GubaCollectorV2 = GubaCollector
GubaCollectorV3 = GubaCollector
GubaCollectorV4 = GubaCollector
GubaCollectorV5 = GubaCollector

__all__ = ['GubaCollector', 'quick_collect']


# ====== 测试入口 ======

if __name__ == "__main__":
    print("=" * 70)
    print("  GubaCollector v5.0 - Hybrid Mode Test")
    print("=" * 70)

    result = quick_collect("600519", pages=2, output_format="dict")

    print(f"\nTest Complete!")
    print(f"   Stock Code: {result['stock_code']}")
    print(f"   Pages: {result['page']}")
    print(f"   Posts Collected: {len(result['posts'])}")
    print(f"   Duration: {result['crawl_duration_ms']:.0f}ms")

    if result['posts']:
        latest = result['posts'][0]
        print(f"\nLatest Post Preview:")
        print(f"   Title: {latest.title[:60]}...")
        print(f"   Author: {latest.author}")
        print(f"   Time: {latest.publish_time}")
        print(f"   Reads: {latest.read_count:,} | Comments: {latest.comment_count}")
