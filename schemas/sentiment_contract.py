"""
LLM Sentiment Analysis Contract (Pydantic V2 Schema)
===================================================

定义大模型结构化输出的标准格式，确保：
- 类型安全（Type Safety）
- 边界校验（Boundary Validation）
- 金融领域专用（Domain-Specific）

使用场景：
- DeepSeek-V3 / Qwen-2.5 情绪分析输出
- Celery 异步任务结果验证
- 时序特征工程（Sentiment MA / Momentum）
"""

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional
from enum import Enum


class ImpactFactor(str, Enum):
    """情绪驱动因子枚举"""
    PERFORMANCE = "业绩"           # Financial performance
    TECHNICAL = "技术面"            # Technical analysis
    INSTITUTIONAL = "主力动向"      # Institutional movement
    SECTOR = "行业利好"             # Sector catalyst
    RETAIL = "散户跟风"             # Retail sentiment
    RUMOR = "小道消息"              # Rumors/Unverified info


class SinglePostSentiment(BaseModel):
    """单条帖子的情绪分析结果"""
    
    title: str = Field(
        ..., 
        description="帖子原始标题",
        min_length=1,
        max_length=200
    )
    
    sentiment_score: float = Field(
        ...,
        description="情绪得分，范围 [-1.0, 1.0]，-1为极度悲观，0为中性，1为极度乐观",
        ge=-1.0,
        le=1.0
    )
    
    confidence: float = Field(
        ...,
        description="大模型对此判断的置信度，范围 [0.0, 1.0]",
        ge=0.0,
        le=1.0
    )
    
    impact_factor: ImpactFactor = Field(
        ...,
        description="驱动情绪的核心因子"
    )
    
    summary: str = Field(
        ...,
        description="一句话核心摘要（不超过100字）",
        min_length=1,
        max_length=100
    )
    
    @field_validator('sentiment_score')
    @classmethod
    def validate_sentiment_score(cls, v):
        """确保情绪得分在合理范围内"""
        if not -1.0 <= v <= 1.0:
            raise ValueError(f'sentiment_score must be between -1.0 and 1.0, got {v}')
        return round(v, 4)
    
    @field_validator('confidence')
    @classmethod
    def validate_confidence(cls, v):
        """确保置信度在合理范围内"""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f'confidence must be between 0.0 and 1.0, got {v}')
        return round(v, 4)


class BatchSentimentResponse(BaseModel):
    """批量帖子情绪分析响应"""
    
    stock_code: str = Field(
        ...,
        description="股票代码（如 600519）",
        pattern=r'^\d{6}$'
    )
    
    average_score: float = Field(
        ...,
        description="本批次整体加权平均情绪分（按置信度加权）",
        ge=-1.0,
        le=1.0
    )
    
    total_posts: int = Field(
        ...,
        description="本批次分析的帖子总数",
        ge=0
    )
    
    bullish_count: int = Field(
        ...,
        description="乐观帖子数（score > 0.3）",
        ge=0
    )
    
    bearish_count: int = Field(
        ...,
        description="悲观帖子数（score < -0.3）",
        ge=0
    )
    
    neutral_count: int = Field(
        ...,
        description="中性帖子数（-0.3 <= score <= 0.3）",
        ge=0
    )
    
    items: List[SinglePostSentiment] = Field(
        ...,
        description="单条帖子分析结果列表",
        min_length=0,
        max_length=100
    )
    
    @property
    def bullish_ratio(self) -> float:
        """乐观占比"""
        if self.total_posts == 0:
            return 0.0
        return self.bullish_count / self.total_posts
    
    @property
    def bearish_ratio(self) -> float:
        """悲观占比"""
        if self.total_posts == 0:
            return 0.0
        return self.bearish_count / self.total_posts
    
    @model_validator(mode='after')
    def compute_stats(self):
        """自动计算统计指标并回写到模型字段"""
        items = self.items
        if not items:
            return self

        total = len(items)
        bullish = sum(1 for item in items if item.sentiment_score > 0.3)
        bearish = sum(1 for item in items if item.sentiment_score < -0.3)
        neutral = total - bullish - bearish

        weighted_sum = sum(item.sentiment_score * item.confidence for item in items)
        weight_sum = sum(item.confidence for item in items)
        avg_score = weighted_sum / weight_sum if weight_sum > 0 else 0.0

        object.__setattr__(self, 'total_posts', total)
        object.__setattr__(self, 'bullish_count', bullish)
        object.__setattr__(self, 'bearish_count', bearish)
        object.__setattr__(self, 'neutral_count', neutral)
        object.__setattr__(self, 'average_score', round(avg_score, 4))

        return self


class SentimentTimeSeries(BaseModel):
    """时序情绪数据（用于计算 Sentiment MA / Momentum）"""
    
    timestamp: str = Field(..., description="时间戳 (ISO 8601)")
    stock_code: str = Field(..., description="股票代码")
    
    raw_score: float = Field(..., description="原始情绪得分")
    ma_5: Optional[float] = Field(None, description="5周期移动平均")
    ma_10: Optional[float] = Field(None, description="10周期移动平均")
    ma_20: Optional[float] = Field(None, description="20周期移动平均")
    
    momentum_5: Optional[float] = Field(None, description="5周期动量（MA斜率）")
    momentum_10: Optional[float] = Field(None, description="10周期动量")
    
    anomaly_flag: bool = Field(False, description="是否为异常点（突变动量）")
    anomaly_type: Optional[str] = Field(None, description="异常类型: spike/drop/reversal")


# ====== LLM Prompt Templates ======

SENTIMENT_ANALYSIS_SYSTEM_PROMPT = """
You are a senior quantitative investment expert and financial market psychologist.
Please analyze the following stock forum post titles from Eastmoney Guba.

Your tasks (complete all items):
1. Evaluate the market sentiment reflected in each post (optimistic/pessimistic/neutral)
2. Identify the core factor driving the sentiment
3. Summarize the core viewpoint in one sentence
4. Provide your confidence assessment

[IMPORTANT] Output Format Requirements:

You must return a JSON object with the following structure (strictly follow):

{
  "stock_code": "stock_code",
  "average_score": 0.0,
  "total_posts": total_post_count,
  "bullish_count": optimistic_post_count,
  "bearish_count": pessimistic_post_count,
  "neutral_count": neutral_post_count,
  "items": [
    {
      "title": "original_post_title",
      "sentiment_score": score(-1.0 to 1.0),
      "confidence": confidence(0.0 to 1.0),
      "impact_factor": "factor_type",
      "summary": "one_sentence_summary"
    },
    ... (one object per post)
  ]
}

[REQUIRED] Each item object MUST contain the following 5 fields (all required):
- title: string, original title (required)
- sentiment_score: number, range[-1.0, 1.0] (required)
- confidence: number, range[0.0, 1.0] (required)
- impact_factor: enum value, must be one of the following (required):
  * "业绩" (Performance)
  * "技术面" (Technical)
  * "主力动向" (Institutional Flow)
  * "行业利好" (Sector Catalyst)
  * "散户跟风" (Retail Sentiment)
  * "小道消息" (Rumor)
- summary: string, one-sentence summary (required)

Scoring Criteria:
- sentiment_score: [-1.0, 1.0]
  * -1.0 ~ -0.6: Extremely pessimistic (panic selling, major negative news)
  * -0.6 ~ -0.3: Pessimistic (worried, cautious)
  * -0.3 ~ 0.3: Neutral (objective description, no clear bias)
  * 0.3 ~ 0.6: Optimistic (bullish, expecting gains)
  * 0.6 ~ 1.0: Extremely optimistic (strongly bullish, major positive news)

[PROHIBITED]:
1. Do not omit any fields
2. Do not add extra fields
3. Do not use markdown code block markers (```json or ```) 
4. Output plain JSON text directly
5. Ensure each element in items array contains all 5 complete fields

Example output (format reference):
{
  "stock_code": "600519",
  "total_posts": 2,
  "items": [
    {
      "title": "茅台突破1300元大关",
      "sentiment_score": 0.7,
      "confidence": 0.85,
      "impact_factor": "主力动向",
      "summary": "市场情绪乐观，资金流入明显"
    }
  ]
}
"""


def build_sentiment_prompt(stock_code: str, posts: List[dict]) -> str:
    """构建用户提示词"""
    
    titles_text = "\n".join([
        f"{i+1}. {post.get('title', '')}" 
        for i, post in enumerate(posts[:50])  # 最多处理50条
    ])
    
    user_prompt = f"""股票代码: {stock_code}

请分析以下 {len(posts)} 条股吧帖子的市场情绪：

{titles_text}

请返回符合 Schema 的 JSON 结果。"""
    
    return user_prompt


__all__ = [
    'ImpactFactor',
    'SinglePostSentiment', 
    'BatchSentimentResponse',
    'SentimentTimeSeries',
    'SENTIMENT_ANALYSIS_SYSTEM_PROMPT',
    'build_sentiment_prompt',
]
