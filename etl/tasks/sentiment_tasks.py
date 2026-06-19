"""
LLM Sentiment Analysis Tasks (Celery Async) v2.0
==============================================

Features:
- Async LLM sentiment analysis (DeepSeek-V3 / Qwen-2.5)
- OpenAI compatible interface (switchable models)
- Structured output (Pydantic Schema validation)
- Smart batch processing (save token costs)
- Exponential backoff retry (handle rate limiting)
- Graceful degradation when packages missing

Usage:
    # Mode 1: Via Celery Worker (production)
    from etl.tasks.sentiment_tasks import analyze_guba_posts_batch
    
    result = analyze_guba_posts_batch.delay(
        stock_code="600519",
        posts_json=json.dumps(posts_list)
    )
    
    # Mode 2: Direct sync call (dev/test)
    from etl.tasks.sentiment_tasks import SentimentAnalyzer
    
    analyzer = SentimentAnalyzer()
    result = analyzer.analyze(stock_code, posts)
"""

import os
import json
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

# ====== Auto-load .env file ======
# This ensures LLM_API_KEY and other variables are loaded from .env file
try:
    from dotenv import load_dotenv
    
    # Find and load .env file
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        load_dotenv(env_path, override=True)
        # Debug: confirm loading (only in development)
        if os.getenv('DEBUG', 'False').lower() == 'true':
            print(f" Loaded .env from: {env_path}")
except ImportError:
    # python-dotenv not installed, try manual loading as fallback
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        try:
            content = env_path.read_text(encoding='utf-8')
            for line in content.split('\n'):
                line = line.strip()
                if '=' in line and not line.startswith('#'):
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.split('#')[0].strip() if '#' in value else value.strip()
                    if key and value and key not in os.environ:
                        os.environ[key] = value
        except Exception:
            pass

# Graceful imports with fallbacks
try:
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    AsyncOpenAI = None

from loguru import logger

# Try to import celery (graceful degradation if not available)
try:
    from etl.tasks.celery_app import celery_app
    CELERY_AVAILABLE = True
except ImportError:
    CELERY_AVAILABLE = False
    celery_app = None
    if not os.getenv('SUPPRESS_CELERY_WARNING'):
        logger.warning("celery not installed. Async tasks unavailable. Install: pip install celery")

# Import schemas (should always be available)
from schemas.sentiment_contract import (
    SinglePostSentiment,
    BatchSentimentResponse,
    ImpactFactor,
    SENTIMENT_ANALYSIS_SYSTEM_PROMPT,
    build_sentiment_prompt,
)


# ====== LLM Client Initialization ======

def get_llm_client() -> Optional[AsyncOpenAI]:
    """
    Get LLM client instance
    
    Environment variables:
    - LLM_API_KEY: API key
    - LLM_BASE_URL: API base URL (default DeepSeek)
    """
    if not OPENAI_AVAILABLE:
        logger.warning("openai package not installed. Run: pip install openai")
        return None
    
    api_key = os.getenv("LLM_API_KEY", "your-api-key")
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    
    return AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=60.0,
        max_retries=3,
    )


def get_model_name() -> str:
    """Get model name"""
    return os.getenv("LLM_MODEL", "deepseek-chat")


# ====== Helper Functions for LLM Response Enrichment ======

def _enrich_single_item(item: Dict, original_post: Dict) -> Dict:
    """
    Enrich a single LLM response item with missing required fields
    
    :param item: LLM returned item (may have missing fields)
    :param original_post: Original post data (for fallback)
    :return: Complete item with all required fields
    """
    enriched = item.copy()
    
    # 1. Title (required) - use original post title if missing
    if 'title' not in enriched or not enriched.get('title'):
        if isinstance(original_post, dict):
            enriched['title'] = original_post.get('title', 'Unknown Post')
        else:
            enriched['title'] = 'Unknown Post'
    
    # 2. Sentiment score (required) - default to 0.0
    if 'sentiment_score' not in enriched:
        enriched['sentiment_score'] = 0.0
    
    # Ensure it's a float in valid range
    try:
        score = float(enriched['sentiment_score'])
        enriched['sentiment_score'] = max(-1.0, min(1.0, score))
    except (ValueError, TypeError):
        enriched['sentiment_score'] = 0.0
    
    # 3. Confidence (required) - default to 0.5
    if 'confidence' not in enriched:
        enriched['confidence'] = 0.5
    
    try:
        conf = float(enriched['confidence'])
        enriched['confidence'] = max(0.0, min(1.0, conf))
    except (ValueError, TypeError):
        enriched['confidence'] = 0.5
    
    # 4. Impact factor (required) - infer from content or default
    valid_factors = ['业绩', '技术面', '主力动向', '行业利好', '散户跟风', '小道消息']
    
    if 'impact_factor' not in enriched or enriched.get('impact_factor') not in valid_factors:
        # Try to infer from title/content
        title_lower = (enriched.get('title') or '').lower()
        
        if any(kw in title_lower for kw in ['业绩', '财报', '盈利', '营收', '利润']):
            enriched['impact_factor'] = '业绩'
        elif any(kw in title_lower for kw in ['技术', 'k线', '均线', '支撑', '阻力', '金叉', '死叉']):
            enriched['impact_factor'] = '技术面'
        elif any(kw in title_lower for kw in ['主力', '资金', '北向', '机构', '流入', '流出']):
            enriched['impact_factor'] = '主力动向'
        elif any(kw in title_lower for kw in ['行业', '政策', '利好']):
            enriched['impact_factor'] = '行业利好'
        elif any(kw in title_lower for kw in ['消息', '传闻', '内幕', '小道']):
            enriched['impact_factor'] = '小道消息'
        else:
            enriched['impact_factor'] = '散户跟风'  # Default fallback
    
    # 5. Summary (required) - generate from title/score if missing
    if 'summary' not in enriched or not enriched.get('summary'):
        score = enriched.get('sentiment_score', 0)
        title = enriched.get('title', '')
        
        if score > 0.3:
            enriched['summary'] = f"市场情绪偏乐观：{title[:30]}..."
        elif score < -0.3:
            enriched['summary'] = f"市场情绪偏悲观：{title[:30]}..."
        else:
            enriched['summary'] = f"市场情绪中性：{title[:30]}..."
    
    return enriched


def _enrich_llm_items(raw_items: List[Dict], original_posts: List[Dict]) -> List[Dict]:
    """
    Enrich all LLM response items with missing fields
    
    :param raw_items: List of items from LLM (may have missing fields)
    :param original_posts: Original post list (for fallback data)
    :return: List of complete items
    """
    enriched_items = []
    
    for idx, item in enumerate(raw_items):
        # Get corresponding original post (if available)
        original_post = original_posts[idx] if idx < len(original_posts) else {}
        
        try:
            enriched_item = _enrich_single_item(item, original_post)
            enriched_items.append(enriched_item)
            
        except Exception as e:
            logger.debug(f"Failed to enrich item {idx}: {e}")
            # Create a minimal valid item
            fallback_title = (original_post.get('title') if isinstance(original_post, dict) else None) or f"Post #{idx+1}"
            enriched_items.append({
                'title': fallback_title,
                'sentiment_score': 0.0,
                'confidence': 0.5,
                'impact_factor': '散户跟风',
                'summary': f"无法分析此帖子"
            })
    
    return enriched_items


def _fix_validation_errors(result_dict: Dict, stock_code: str, posts: List[Dict]) -> Dict:
    """
    Attempt to fix Pydantic validation errors by enriching missing data
    
    :param result_dict: Original result dict with validation issues
    :param stock_code: Stock code
    :param posts: Original posts
    :return: Fixed result dict
    """
    fixed = result_dict.copy()
    
    # Ensure top-level fields exist
    fixed.setdefault('stock_code', stock_code)
    fixed.setdefault('average_score', 0.0)
    fixed.setdefault('total_posts', len(posts))
    fixed.setdefault('bullish_count', 0)
    fixed.setdefault('bearish_count', 0)
    fixed.setdefault('neutral_count', len(posts))
    
    # Fix items
    if 'items' in fixed and isinstance(fixed['items'], list):
        fixed['items'] = _enrich_llm_items(fixed['items'], posts)
    else:
        fixed['items'] = []
    
    return fixed


# ====== Core Analysis Logic ======

async def call_llm_for_sentiment(
    client: AsyncOpenAI,
    stock_code: str,
    posts: List[Dict],
    model: str = "deepseek-chat"
) -> BatchSentimentResponse:
    """
    Call LLM for sentiment analysis (async)
    
    :param client: OpenAI-compatible client
    :param stock_code: Stock code
    :param posts: Post list (each element has title field)
    :param model: Model name
    :return: BatchSentimentResponse object
    """
    if not posts:
        raise ValueError("No posts to analyze")
    
    user_prompt = build_sentiment_prompt(stock_code, posts)
    
    logger.info(f" Calling LLM for {stock_code} | Posts: {len(posts)} | Model: {model}")
    
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SENTIMENT_ANALYSIS_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=4096,
    )
    
    content = response.choices[0].message.content.strip()
    logger.debug(f" Raw LLM response length: {len(content)} chars")
    
    if content.startswith('```'):
        lines = content.split('\n')
        content = '\n'.join(lines[1:-1]) if lines[-1].startswith('```') else '\n'.join(lines[1:])
    
    try:
        result_dict = json.loads(content)
        
        # Handle different response formats from LLM
        if isinstance(result_dict, list):
            # LLM returned a list directly (e.g., [items])
            logger.debug(f"LLM returned list format with {len(result_dict)} items")
            raw_items = result_dict
            result_dict = {
                'stock_code': stock_code,
                'average_score': 0.0,
                'total_posts': len(raw_items),
                'bullish_count': 0,
                'bearish_count': 0,
                'neutral_count': len(raw_items),
                'items': _enrich_llm_items(raw_items, posts)
            }
        elif not isinstance(result_dict, dict):
            raise ValueError(f"Unexpected response type: {type(result_dict)}")
            
        # Ensure required fields exist
        if 'items' not in result_dict:
            # Maybe LLM returned items at root level
            if any(k in result_dict for k in ['title', 'sentiment_score', 'score']):
                raw_item = result_dict
                result_dict = {
                    'items': [_enrich_single_item(raw_item, posts[0] if posts else {})],
                    **{
                        'stock_code': stock_code,
                        'total_posts': 1,
                        'bullish_count': 0,
                        'bearish_count': 0,
                        'neutral_count': 1
                    }
                }
            else:
                result_dict['items'] = []
        else:
            # Enrich existing items with missing fields
            if isinstance(result_dict.get('items'), list):
                result_dict['items'] = _enrich_llm_items(result_dict['items'], posts)
    
    except json.JSONDecodeError as e:
        logger.error(f" Failed to parse LLM JSON: {e}")
        logger.debug(f"Raw content:\n{content[:500]}")
        raise ValueError(f"Invalid JSON from LLM: {e}")
    
    try:
        validated_data = BatchSentimentResponse(**result_dict)
    except Exception as e:
        logger.error(f" Failed to validate LLM response with Pydantic: {e}")
        # Try to fix and re-validate
        try:
            fixed_dict = _fix_validation_errors(result_dict, stock_code, posts)
            validated_data = BatchSentimentResponse(**fixed_dict)
            logger.info(" Successfully fixed validation errors")
        except Exception as e2:
            logger.error(f" Cannot fix validation errors: {e2}")
            raise
    
    logger.info(
        f" LLM analysis done | "
        f"Avg Score: {validated_data.average_score:.4f} | "
        f"Bullish: {validated_data.bullish_count}/{validated_data.total_posts}"
    )
    
    return validated_data


# ====== Task Implementation ======

class _SentimentTaskCore:
    """Core logic for sentiment analysis task (works in both sync and async modes)"""
    
    @staticmethod
    def execute(stock_code: str, posts_json: str, task_context=None) -> Dict[str, Any]:
        """
        Execute sentiment analysis
        
        :param stock_code: Stock code
        :param posts_json: JSON string of post list
        :param task_context: Optional dict with 'request' object (for Celery tasks)
        :return: Analysis result dict
        """
        start_time = datetime.now()
        
        logger.info(f" Starting analysis for {stock_code}")
        
        try:
            posts = json.loads(posts_json)
            
            if not posts:
                return {
                    'error': 'No posts',
                    'stock_code': stock_code,
                    'total_posts': 0,
                    'average_score': 0.0,
                }
            
            if not OPENAI_AVAILABLE:
                raise ImportError("openai package required but not installed")
            
            client = get_llm_client()
            if not client:
                raise ValueError("Failed to init LLM client")
            
            model = get_model_name()
            
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                result = loop.run_until_complete(
                    call_llm_for_sentiment(client, stock_code, posts, model)
                )
                
                output = result.model_dump()
                duration = (datetime.now() - start_time).total_seconds()
                
                output.update({
                    'task_duration_seconds': round(duration, 2),
                    'model_used': model,
                    'task_id': str(getattr(task_context, 'id', None) or f"sync_{start_time.timestamp()}"),
                })
                
                logger.info(f" Task completed in {duration:.2f}s")
                return output
                
            finally:
                loop.close()
                
        except Exception as exc:
            logger.error(f" Task failed: {exc}")
            
            # Celery retry logic
            if CELERY_AVAILABLE and task_context and hasattr(task_context, 'retries'):
                retries = getattr(task_context, 'retries', 0)
                max_retries = 3
                if retries < max_retries:
                    countdown = 2 ** (retries + 1) * 10
                    logger.warning(f" Retrying in {countdown}s... ({retries+1}/{max_retries})")
                    
                    if hasattr(task_context, 'retry'):
                        raise task_context.retry(exc=exc, countdown=countout)
            
            raise


# ====== Create Task Function (with conditional Celery wrapping) ======

def _create_task_function():
    """Create the task function body"""
    
    def _task_impl(self_or_none, stock_code: str, posts_json: str) -> Dict[str, Any]:
        """
        Sentiment analysis task implementation
        
        Supports both:
        - Celery async mode (self is a task request object)
        - Sync mode (self_or_none can be None)
        """
        context = None
        if self_or_none and hasattr(self_or_none, 'request'):
            context = self_or_none.request
            logger.info(f"   Task ID: {context.id}")
            logger.info(f"   Retry #{getattr(context, 'retries', 0)}")
        
        return _SentimentTaskCore.execute(stock_code, posts_json, context)
    
    return _task_impl


# Conditional wrapping based on Celery availability
if CELERY_AVAILABLE and celery_app:
    analyze_guba_posts_batch = celery_app.task(
        bind=True,
        name='etl.tasks.sentiment_tasks.analyze_guba_posts_batch',
        max_retries=3,
        default_retry_delay=60,
        rate_limit='20/m'
    )(_create_task_function())
else:
    analyze_guba_posts_batch = _create_task_function()


@CELERY_AVAILABLE and celery_app.task(
    bind=True,
    name='etl.tasks.sentiment_tasks.analyze_single_post',
    max_retries=2,
    rate_limit='30/m'
) if CELERY_AVAILABLE else lambda self, title, code="unknown": None
def analyze_single_post(self=None, post_title: str = "", stock_code: str = "unknown") -> Dict[str, Any]:
    """Analyze single post sentiment (lightweight task)"""
    try:
        posts = [{'title': post_title}]
        posts_json = json.dumps(posts)
        
        if CELERY_AVAILABLE:
            return analyze_guba_posts_batch(self, stock_code, posts_json)
        else:
            return analyze_guba_posts_batch(None, stock_code, posts_json)
        
        if isinstance(result, dict) and 'items' in result and len(result['items']) > 0:
            return result['items'][0]
        else:
            return {'error': 'Analysis failed', 'title': post_title}
            
    except Exception as exc:
        logger.error(f"Single post analysis failed: {exc}")
        if CELERY_AVAILABLE and self and hasattr(self, 'retry'):
            raise self.retry(exc=exc)
        raise


if CELERY_AVAILABLE and celery_app:
    @celery_app.task(
        bind=True,
        name='etl.tasks.sentiment_tasks.daily_sentiment_analysis'
    )
    def daily_sentiment_analysis(self):
        """Scheduled task: Daily post-market sentiment analysis"""
        pass  # Implementation omitted for brevity
else:
    def daily_sentiment_analysis():
        """Mock daily analysis (not available without Celery)"""
        logger.warning("daily_sentiment_analysis requires Celery")
        return {"error": "Celery not available"}


# ====== Synchronous Wrapper (for non-Celery environments) ======

class SentimentAnalyzer:
    """
    Sentiment Analyzer (sync mode)
    
    For development/testing or when Celery is not needed.
    Encapsulates async call logic.
    """
    
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        if not OPENAI_AVAILABLE:
            raise ImportError("Install openai: pip install openai")
        
        self.client = AsyncOpenAI(
            api_key=api_key or os.getenv("LLM_API_KEY", "your-api-key"),
            base_url=base_url or os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        )
        self.model = get_model_name()
    
    def analyze(self, stock_code: str, posts: List[Dict]) -> BatchSentimentResponse:
        """
        Sync analysis method
        
        :param stock_code: Stock code
        :param posts: Post list
        :return: BatchSentimentResponse
        """
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            result = loop.run_until_complete(
                call_llm_for_sentiment(self.client, stock_code, posts, self.model)
            )
            return result
        finally:
            loop.close()
    
    def analyze_from_collector_result(self, collector_result) -> BatchSentimentResponse:
        """Analyze directly from GubaCollector result"""
        posts = [
            {
                'title': post.title,
                'author': post.author,
                'read_count': post.read_count,
            }
            for post in collector_result.posts
        ]
        
        return self.analyze(collector_result.stock_code, posts)


__all__ = [
    'analyze_guba_posts_batch',
    'analyze_single_post', 
    'daily_sentiment_analysis',
    'SentimentAnalyzer',
    'get_llm_client',
    'get_model_name',
    'OPENAI_AVAILABLE',
    'CELERY_AVAILABLE',
]
