import json
from typing import Any, Optional, Union
from datetime import timedelta
import redis.asyncio as aioredis
from redis import Redis

from config.settings import settings


class RedisCacheManager:
    """Redis缓存管理器 - 支持同步/异步操作、自动序列化"""
    
    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None
        self._sync_redis: Optional[Redis] = None
        
    async def connect(self):
        """建立异步Redis连接（带连接池）"""
        self._redis = aioredis.from_url(
            settings.redis_url,
            max_connections=settings.redis_max_connections,
            decode_responses=True,  # 自动解码为字符串
            socket_timeout=5,
            socket_connect_timeout=5,
            retry_on_timeout=True,
        )
        
    def get_sync_connection(self) -> Redis:
        """获取同步Redis连接（用于Celery等同步场景）"""
        if not self._sync_redis:
            self._sync_redis = Redis.from_url(
                settings.redis_url,
                max_connections=settings.redis_max_connections,
                decode_responses=True,
                socket_timeout=5,
            )
        return self._sync_redis
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        serialize: bool = True
    ):
        """
        设置缓存值
        :param key: 缓存键
        :param value: 缓存值（支持dict/list等复杂类型）
        :param ttl: 过期时间（秒），默认使用配置中的TTL
        :param serialize: 是否JSON序列化
        """
        if not self._redis:
            await self.connect()
            
        if ttl is None:
            ttl = settings.redis_cache_ttl_seconds
            
        if serialize and isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
            
        await self._redis.setex(key, ttl, value)
    
    async def get(self, key: str, deserialize: bool = True) -> Optional[Any]:
        """
        获取缓存值
        :param key: 缓存键
        :param deserialize: 是否反序列化JSON
        """
        if not self._redis:
            await self.connect()
            
        value = await self._redis.get(key)
        
        if value is None:
            return None
            
        if deserialize:
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
                
        return value
    
    async def delete(self, *keys: str):
        """删除一个或多个缓存键"""
        if not self._redis:
            await self.connect()
            
        await self._redis.delete(*keys)
    
    async def exists(self, *keys: str) -> bool:
        """检查键是否存在"""
        if not self._redis:
            await self.connect()
            
        return await self._redis.exists(*keys) > 0
    
    async def set_hash(
        self,
        name: str,
        mapping: dict,
        ttl: Optional[int] = None
    ):
        """设置Hash类型缓存（适合存储对象属性）"""
        if not self._redis:
            await self.connect()
            
        # 序列化所有值为JSON字符串
        serialized_mapping = {
            k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
            for k, v in mapping.items()
        }
        
        await self._redis.hset(name, mapping=serialized_mapping)
        
        if ttl:
            await self._redis.expire(name, ttl)
    
    async def get_hash(self, name: str, key: Optional[str] = None) -> Any:
        """获取Hash缓存值"""
        if not self._redis:
            await self.connect()
            
        if key:
            value = await self._redis.hget(name, key)
            if value:
                try:
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return value
            return None
        else:
            # 获取整个Hash的所有字段
            raw_data = await self._redis.hgetall(name)
            result = {}
            for k, v in raw_data.items():
                try:
                    result[k] = json.loads(v)
                except (json.JSONDecodeError, TypeError):
                    result[k] = v
            return result
    
    async def increment(self, key: str, amount: int = 1) -> int:
        """原子递增操作（适合计数器场景）"""
        if not self._redis:
            await self.connect()
            
        return await self._redis.incrby(key, amount)
    
    async def get_redis(self) -> aioredis.Redis:
        """获取并确保初始化异步Redis连接"""
        if not self._redis:
            await self.connect()
        return self._redis

    async def close(self):
        """关闭Redis连接"""
        if self._redis:
            await self._redis.close()
        if self._sync_redis:
            self._sync_redis.close()


# 全局Redis缓存管理器实例
cache_manager = RedisCacheManager()


# 便捷装饰器：函数结果缓存
def cache_result(ttl: int = 300, key_prefix: str = "cache"):
    """
    函数结果缓存装饰器
    用法：
        @cache_result(ttl=60, key_prefix="stock_price")
        async def get_stock_price(code: str) -> dict:
            ...
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # 生成缓存键（基于函数名和参数）
            cache_key = f"{key_prefix}:{func.__name__}:{str(args)}:{str(kwargs)}"
            
            # 尝试从缓存获取
            cached = await cache_manager.get(cache_key)
            if cached is not None:
                return cached
                
            # 执行原函数并缓存结果
            result = await func(*args, **kwargs)
            await cache_manager.set(cache_key, result, ttl=ttl)
            
            return result
        return wrapper
    return decorator
