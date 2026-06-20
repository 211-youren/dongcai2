import json
from typing import Any, Optional, Union
from datetime import timedelta
import redis.asyncio as aioredis
from redis import Redis
import time
import copy

from config.settings import settings


class RedisCacheManager:
    """Redis缓存管理器 - 支持同步/异步操作、自动序列化，无连接时自动切换为内存兜底"""
    
    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None
        self._sync_redis: Optional[Redis] = None
        self._use_fallback = False
        self._mem_fallback = {}  # 结构: {key: {"value": val, "expire_at": timestamp_or_none}}
        
    async def connect(self):
        """建立异步Redis连接（带连接池）"""
        try:
            self._redis = aioredis.from_url(
                settings.redis_url,
                max_connections=settings.redis_max_connections,
                decode_responses=True,  # 自动解码为字符串
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True,
            )
            # 立即进行一次 ping 检查以确认 Redis 服务就绪
            await self._redis.ping()
            self._use_fallback = False
            import logging
            logging.getLogger(__name__).info("Successfully connected to Redis server.")
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                f"Redis connection failed, gracefully fall back to local in-memory cache: {e}"
            )
            self._use_fallback = True
            self._redis = None
            
    def get_sync_connection(self) -> Redis:
        """获取同步Redis连接"""
        if not self._sync_redis:
            try:
                self._sync_redis = Redis.from_url(
                    settings.redis_url,
                    max_connections=settings.redis_max_connections,
                    decode_responses=True,
                    socket_timeout=5,
                )
                self._sync_redis.ping()
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Sync Redis connection failed: {e}. Sync operations may fail.")
        return self._sync_redis
    
    def _get_mem_value(self, key: str, deserialize: bool = True) -> Optional[Any]:
        """从内存缓存中获取值，并处理过期逻辑"""
        if key not in self._mem_fallback:
            return None
        
        data = self._mem_fallback[key]
        expire_at = data.get("expire_at")
        if expire_at is not None and time.time() > expire_at:
            self._mem_fallback.pop(key, None)
            return None
            
        value = data.get("value")
        
        # 深度拷贝，防止在内存中共享修改
        try:
            value_copy = copy.deepcopy(value)
        except Exception:
            value_copy = value
            
        if deserialize and isinstance(value_copy, str):
            try:
                return json.loads(value_copy)
            except (json.JSONDecodeError, TypeError):
                return value_copy
        return value_copy

    def _set_mem_value(self, key: str, value: Any, ttl: Optional[int] = None, serialize: bool = True):
        """写入内存缓存，处理序列化与过期时间"""
        if ttl is None:
            ttl = settings.redis_cache_ttl_seconds
            
        expire_at = time.time() + ttl if ttl else None
        
        # 为了行为一致，如果是 dict/list 并且要 serialize，我们转为 JSON 字符串
        if serialize and isinstance(value, (dict, list)):
            try:
                value = json.dumps(value, ensure_ascii=False)
            except Exception:
                pass
                
        self._mem_fallback[key] = {
            "value": value,
            "expire_at": expire_at
        }

    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        serialize: bool = True
    ):
        if self._use_fallback:
            self._set_mem_value(key, value, ttl, serialize)
            return

        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                self._set_mem_value(key, value, ttl, serialize)
                return
                
            if ttl is None:
                ttl = settings.redis_cache_ttl_seconds
                
            if serialize and isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
                
            await self._redis.setex(key, ttl, value)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis set failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            self._set_mem_value(key, value, ttl, serialize)
    
    async def get(self, key: str, deserialize: bool = True) -> Optional[Any]:
        if self._use_fallback:
            return self._get_mem_value(key, deserialize)

        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                return self._get_mem_value(key, deserialize)
                
            value = await self._redis.get(key)
            if value is None:
                return None
                
            if deserialize:
                try:
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return value
            return value
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis get failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            return self._get_mem_value(key, deserialize)
    
    async def delete(self, *keys: str):
        # 无论是否 fallback，均清理内存，防止不一致
        for key in keys:
            self._mem_fallback.pop(key, None)
            
        if self._use_fallback:
            return
            
        try:
            if not self._redis:
                await self.connect()
            if not self._use_fallback:
                await self._redis.delete(*keys)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis delete failed: {e}")
            self._use_fallback = True
    
    async def exists(self, *keys: str) -> bool:
        if self._use_fallback:
            # 简化版：只要有一个键在内存且未过期就算存在
            for key in keys:
                if self._get_mem_value(key, deserialize=False) is not None:
                    return True
            return False
            
        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                for key in keys:
                    if self._get_mem_value(key, deserialize=False) is not None:
                        return True
                return False
            return await self._redis.exists(*keys) > 0
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis exists failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            for key in keys:
                if self._get_mem_value(key, deserialize=False) is not None:
                    return True
            return False
    
    async def set_hash(
        self,
        name: str,
        mapping: dict,
        ttl: Optional[int] = None
    ):
        if self._use_fallback:
            self._set_mem_value(f"hash:{name}", mapping, ttl, serialize=False)
            return
            
        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                self._set_mem_value(f"hash:{name}", mapping, ttl, serialize=False)
                return
                
            serialized_mapping = {
                k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
                for k, v in mapping.items()
            }
            await self._redis.hset(name, mapping=serialized_mapping)
            if ttl:
                await self._redis.expire(name, ttl)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis set_hash failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            self._set_mem_value(f"hash:{name}", mapping, ttl, serialize=False)
    
    async def get_hash(self, name: str, key: Optional[str] = None) -> Any:
        if self._use_fallback:
            mapping = self._get_mem_value(f"hash:{name}", deserialize=False)
            if not mapping:
                return {} if key is None else None
            if key:
                return mapping.get(key)
            return mapping

        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                mapping = self._get_mem_value(f"hash:{name}", deserialize=False)
                if not mapping:
                    return {} if key is None else None
                if key:
                    return mapping.get(key)
                return mapping
                
            if key:
                value = await self._redis.hget(name, key)
                if value:
                    try:
                        return json.loads(value)
                    except (json.JSONDecodeError, TypeError):
                        return value
                return None
            else:
                raw_data = await self._redis.hgetall(name)
                result = {}
                for k, v in raw_data.items():
                    try:
                        result[k] = json.loads(v)
                    except (json.JSONDecodeError, TypeError):
                        result[k] = v
                return result
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis get_hash failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            mapping = self._get_mem_value(f"hash:{name}", deserialize=False)
            if not mapping:
                return {} if key is None else None
            if key:
                return mapping.get(key)
            return mapping
    
    async def increment(self, key: str, amount: int = 1) -> int:
        if self._use_fallback:
            val = self._get_mem_value(key, deserialize=True) or 0
            new_val = val + amount
            self._set_mem_value(key, new_val, ttl=3600*24, serialize=False)
            return new_val

        try:
            if not self._redis:
                await self.connect()
            if self._use_fallback:
                val = self._get_mem_value(key, deserialize=True) or 0
                new_val = val + amount
                self._set_mem_value(key, new_val, ttl=3600*24, serialize=False)
                return new_val
            return await self._redis.incrby(key, amount)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Redis increment failed, switching to in-memory fallback: {e}")
            self._use_fallback = True
            val = self._get_mem_value(key, deserialize=True) or 0
            new_val = val + amount
            self._set_mem_value(key, new_val, ttl=3600*24, serialize=False)
            return new_val
    
    async def get_redis(self) -> aioredis.Redis:
        """获取并确保初始化异步Redis连接"""
        if not self._redis and not self._use_fallback:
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
