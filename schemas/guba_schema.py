"""
东方财富股吧（Guba）数据 Schema 定义 (Pydantic V2 Compatible)
=========================================================

Pydantic 数据模型 - 确保所有爬取数据符合标准格式

核心数据结构：
1. GubaPost: 单条帖子信息（标题、内容、互动数据）
2. GubaSentiment: LLM 提取的情绪分析结果
3. GubaPostList: 批量帖子列表（带分页元信息）

使用场景：
- 股吧帖子爬取后的标准化存储
- LLM 情绪分析的输入/输出格式校验
- 与第二阶段技术指标的特征对齐
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator
from enum import Enum


class SentimentPolarity(str, Enum):
    """情绪极性枚举"""
    EXTREMELY_BEARISH = "extremely_bearish"   # 极度悲观 (-1.0 ~ -0.8)
    BEARISH = "bearish"                       # 悲观 (-0.8 ~ -0.3)
    NEUTRAL = "neutral"                         # 中性 (-0.3 ~ 0.3)
    BULLISH = "bullish"                         # 乐观 (0.3 ~ 0.8)
    EXTREMELY_BULLISH = "extremely_bullish"     # 极度乐观 (0.8 ~ 1.0)


class EventType(str, Enum):
    """事件类型分类"""
    EARNINGS_BEAT = "earnings_beat"
    EARNINGS_MISS = "earnings_miss"
    EXECUTIVE_CHANGE = "executive_change"
    SHAREHOLDER_CHANGE = "shareholder_change"
    DIVIDEND = "dividend"
    REPURCHASE = "repurchase"
    INDUSTRY_POSITIVE = "industry_positive"
    INDUSTRY_NEGATIVE = "industry_negative"
    POLICY_IMPACT = "policy_impact"
    RUMOR = "rumor"
    SPECULATION = "speculation"
    TECHNICAL_SIGNAL = "technical_signal"
    UNKNOWN = "unknown"


class GubaPost(BaseModel):
    """
    东方财富股吧单条帖子数据模型
    
    数据来源：https://guba.eastmoney.com/list,600519.html
    """
    
    post_id: str = Field(..., description="帖子唯一ID")
    stock_code: str = Field(..., description="股票代码", example="600519")
    stock_name: Optional[str] = Field(None, description="股票名称", example="贵州茅台")
    
    title: str = Field(..., min_length=1, max_length=200, description="帖子标题")
    summary: Optional[str] = Field(None, max_length=500, description="帖子摘要/首段内容")
    content: Optional[str] = Field(None, description="完整帖子正文")
    
    author: str = Field(..., description="发帖人昵称")
    author_level: Optional[int] = Field(None, ge=1, le=10, description="用户等级")
    is_vip: bool = Field(False, description="是否VIP用户")
    
    publish_time: datetime = Field(..., description="发帖时间")
    last_reply_time: Optional[datetime] = Field(None, description="最后回复时间")
    
    read_count: int = Field(0, ge=0, description="阅读次数")
    comment_count: int = Field(0, ge=0, description="评论数")
    like_count: int = Field(0, ge=0, description="点赞数")
    dislike_count: int = Field(0, ge=0, description="点踩数")
    
    post_type: str = Field("original", description="帖子类型: original/reply/digest")
    source_url: str = Field(..., description="原始URL")
    crawled_at: datetime = Field(default_factory=datetime.now, description="采集时间戳")
    
    @field_validator('title')
    @classmethod
    def validate_title_not_empty(cls, v):
        if not v or v.strip() == '':
            raise ValueError('标题不能为空')
        return v.strip()
    
    @field_validator('publish_time', mode='before')
    @classmethod
    def parse_datetime(cls, v):
        """支持多种时间格式的自动解析"""
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            formats = [
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y-%m-%d",
                "%Y/%m/%d %H:%M:%S",
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(v, fmt)
                except ValueError:
                    continue
        return v

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
        extra = "forbid"


class GubaSentiment(BaseModel):
    """
    LLM 情绪分析结果模型
    
    由金融大模型（DeepSeek-V3/Qwen-2.5）对帖子文本进行结构化抽取
    """
    
    sentiment_score: float = Field(
        ..., 
        ge=-1.0, 
        le=1.0,
        description="情绪极性分数: -1(极度悲观) ~ 1(极度乐观)"
    )
    sentiment_polarity: SentimentPolarity = Field(
        ..., 
        description="情绪极性类别"
    )
    
    confidence: float = Field(
        ..., 
        ge=0.0, 
        le=1.0,
        description="模型置信度 [0, 1]"
    )
    
    event_type: EventType = Field(
        default=EventType.UNKNOWN,
        description="事件类型"
    )
    event_description: Optional[str] = Field(
        None, 
        description="事件详细描述"
    )
    
    mentioned_stocks: Optional[List[str]] = Field(None)
    mentioned_sectors: Optional[List[str]] = Field(None)
    key_numbers: Optional[Dict[str, float]] = Field(None)
    
    reasoning: Optional[str] = Field(None, max_length=1000)
    model_used: str = Field("deepseek-v3", description="使用的模型名称")
    analysis_timestamp: datetime = Field(default_factory=datetime.now)
    
    @field_validator('sentiment_score')
    @classmethod
    def validate_score_range(cls, v):
        if not -1.0 <= v <= 1.0:
            raise ValueError('sentiment_score 必须在 [-1, 1] 范围内')
        return round(v, 4)
    
    @model_validator(mode='after')
    def sync_polarity_with_score(self):
        """自动根据score推断polarity（如果未显式指定）"""
        score = self.sentiment_score
        
        if score >= 0.8:
            polarity = SentimentPolarity.EXTREMELY_BULLISH
        elif score >= 0.3:
            polarity = SentimentPolarity.BULLISH
        elif score >= -0.3:
            polarity = SentimentPolarity.NEUTRAL
        elif score >= -0.8:
            polarity = SentimentPolarity.BEARISH
        else:
            polarity = SentimentPolarity.EXTREMELY_BEARISH
        
        object.__setattr__(self, 'sentiment_polarity', polarity)
        return self

    class Config:
        use_enum_values = True


class EnrichedGubaPost(GubaPost):
    """增强版帖子模型（帖子 + 情绪分析结果）"""
    
    sentiment: Optional[GubaSentiment] = Field(None)
    
    sentiment_ma_5: Optional[float] = Field(None)
    sentiment_momentum: Optional[float] = Field(None)
    
    resonance_signal: bool = Field(False)
    signal_strength: float = Field(0.0, ge=0.0, le=1.0)


class GubaPostList(BaseModel):
    """股吧帖子批量列表（分页响应）"""
    
    stock_code: str = Field(..., description="目标股票代码")
    page: int = Field(1, ge=1, description="当前页码")
    page_size: int = Field(20, ge=1, le=100, description="每页数量")
    total_count: int = Field(0, ge=0, description="总记录数")
    has_more: bool = Field(False, description="是否有更多数据")
    
    posts: List[GubaPost] = Field(default_factory=list)
    
    avg_sentiment: Optional[float] = Field(None)
    post_velocity: float = Field(0.0)
    hot_topics: Optional[List[Dict]] = Field(None)
    
    crawled_at: datetime = Field(default_factory=datetime.now)
    crawl_duration_ms: float = Field(...)
    
    @field_validator('posts')
    @classmethod
    def validate_posts_not_empty(cls, v):
        if len(v) == 0:
            pass
        return v
    
    def to_dataframe(self) -> 'pd.DataFrame':
        """转换为 Pandas DataFrame"""
        import pandas as pd
        
        data = []
        for post in self.posts:
            row = {
                'post_id': post.post_id,
                'title': post.title,
                'author': post.author,
                'publish_time': post.publish_time,
                'read_count': post.read_count,
                'comment_count': post.comment_count,
                'like_count': post.like_count,
            }
            
            if hasattr(post, 'sentiment') and post.sentiment:
                row.update({
                    'sentiment_score': post.sentiment.sentiment_score,
                    'confidence': post.sentiment.confidence,
                    'event_type': post.sentiment.event_type,
                })
            
            data.append(row)
        
        return pd.DataFrame(data)
