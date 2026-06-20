import os
import json
import logging
import asyncio
from typing import Dict, Any, Optional
from openai import AsyncOpenAI
from infrastructure.cache.redis_client import cache_manager

logger = logging.getLogger(__name__)

# Global semaphores to control concurrent calls to LLM API
ONLINE_SEMAPHORE = None
BATCH_SEMAPHORE = None

def get_semaphore(mode: str):
    global ONLINE_SEMAPHORE, BATCH_SEMAPHORE
    from config.settings import settings
    if mode == "batch":
        if BATCH_SEMAPHORE is None:
            limit = settings.batch_llm_max_concurrency or 5
            BATCH_SEMAPHORE = asyncio.Semaphore(limit)
        return BATCH_SEMAPHORE
    else:
        if ONLINE_SEMAPHORE is None:
            limit = settings.online_llm_max_concurrency or 3
            ONLINE_SEMAPHORE = asyncio.Semaphore(limit)
        return ONLINE_SEMAPHORE


class BaseAgent:
    """所有 AI 角色智能体的基类 - 共享缓存读取与通用 LLM 接口"""

    def __init__(self, role: str, system_prompt: str, mode: str = "online"):
        self.role = role
        self.system_prompt = system_prompt
        self.mode = mode

        from config.settings import settings
        
        # Determine credentials based on mode (online vs batch)
        if mode == "batch":
            self.api_key = settings.batch_llm_api_key or os.getenv("BATCH_LLM_API_KEY") or os.getenv("LLM_API_KEY")
            self.base_url = settings.batch_llm_base_url or os.getenv("BATCH_LLM_BASE_URL") or os.getenv("LLM_BASE_URL") or "https://api.deepseek.com/v1"
            self.model = settings.batch_llm_model or os.getenv("BATCH_LLM_MODEL") or os.getenv("LLM_MODEL") or "deepseek-chat"
        else:
            self.api_key = settings.online_llm_api_key or os.getenv("ONLINE_LLM_API_KEY") or os.getenv("LLM_API_KEY")
            self.base_url = settings.online_llm_base_url or os.getenv("ONLINE_LLM_BASE_URL") or os.getenv("LLM_BASE_URL") or "https://api.deepseek.com/v1"
            self.model = settings.online_llm_model or os.getenv("ONLINE_LLM_MODEL") or os.getenv("LLM_MODEL") or "deepseek-chat"

        # Safe fallback if specific config values are not resolved
        if not self.api_key:
            self.api_key = os.getenv("LLM_API_KEY")
        if not self.base_url or self.base_url == "https://api.deepseek.com/v1":
            self.base_url = os.getenv("LLM_BASE_URL") or "https://api.deepseek.com/v1"
        if not self.model or self.model == "deepseek-chat":
            self.model = os.getenv("LLM_MODEL") or "deepseek-chat"

        if self.api_key:
            self.client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        else:
            self.client = None

    async def get_context_pack(self, stock_code: str) -> Dict[str, Any]:
        """从 Redis 获取唯一的个股数据快照，确保单次诊断过程中各 Agent 的数据强一致性"""
        cache_key = f"stock_diagnose_pack:{stock_code}"
        pack = await cache_manager.get(cache_key)
        if not pack:
            logger.warning(f"Cache key {cache_key} not found in Redis!")
            return {}
        return pack

    async def call_llm(self, prompt: str, json_mode: bool = False, temperature: float = 0.1) -> str:
        """异步调用 LLM"""
        if not self.client:
            raise ValueError(f"LLM API Key not configured for Agent: {self.role}")

        kwargs = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": prompt}
            ],
            "temperature": temperature,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        # Get concurrency semaphore according to routing mode
        sem = get_semaphore(self.mode)
        async with sem:
            try:
                response = await self.client.chat.completions.create(**kwargs)
                return response.choices[0].message.content
            except Exception as e:
                logger.error(f"Agent {self.role} LLM call failed: {e}")
                raise

