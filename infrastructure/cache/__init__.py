# Redis缓存管理器
from .redis_client import (
    cache_manager,
    RedisCacheManager,
    cache_result,
)

__all__ = [
    'cache_manager',
    'RedisCacheManager',
    'cache_result',
]
