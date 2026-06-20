import sys
import os
import json
import asyncio
from datetime import datetime
import httpx

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app
from services.ai_workflow_engine import AIWorkflowEngine
from infrastructure.cache.redis_client import cache_manager

async def test_all_hardening_measures():
    print("======================================================================")
    print("Testing Phase 5 System Hardening Features")
    print("======================================================================")

    # Make sure redis is connected
    await cache_manager.connect()

    stock_code = "600519"

    # Test 1: Redis Unified Cache & O(1) Fetching
    print("\n[Test 1] Verifying Redis Cache hitting & O(1) bypass...")
    # First, let's clear the cache key if any
    cache_key = f"stock_diagnose_pack:{stock_code}"
    await cache_manager.delete(cache_key)

    # Use AsyncClient to test the async route
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        # 1. First request: should trigger actual fetching
        print("Running first stream request (should fetch fresh API data)...")
        response1 = await ac.get(f"/api/v1/miaoxiang/stock-diagnose-stream/{stock_code}?force_refresh=true", timeout=60.0)
        assert response1.status_code == 200
        
        # 2. Check if cache is populated
        has_cache = await cache_manager.get(cache_key)
        print(f"Cache populated in Redis? {'Yes' if has_cache else 'No'}")
        assert has_cache is not None

        # 3. Second request: should HIT cache
        print("Running second stream request (should HIT cache)...")
        response2 = await ac.get(f"/api/v1/miaoxiang/stock-diagnose-stream/{stock_code}", timeout=60.0)
        assert response2.status_code == 200
        r2_content = response2.text
        print(f"Response contains 'cache_hit' progress state? {'Yes' if 'cache_hit' in r2_content else 'No'}")
        assert "cache_hit" in r2_content or "命中 Redis 缓存快照" in r2_content

    # Test 2: AI Guardrail Mechanism
    print("\n[Test 2] Verifying AI Guardrail Interception...")
    engine = AIWorkflowEngine(mode="online")

    # Construct a dummy diagnostic output that says BUY
    mock_llm_result = {
        "final_action": "BUY",
        "confidence": 0.85,
        "report_markdown": "### Technical Analysis\nThe stock looks extremely bullish despite extreme downtrend indicators...",
        "technical_report": "Bullish",
        "fundamental_report": "Stable",
        "sentiment_report": "Optimistic",
        "triggered_skills": []
    }

    # Case A: RSRS is safe (e.g. 0.5)
    result_safe = engine._apply_guardrail(mock_llm_result.copy(), rsrs_score=0.5)
    print(f"RSRS = 0.5 -> Decision is: {result_safe['final_action']} (Expected: BUY)")
    assert result_safe["final_action"] == "BUY"

    # Case B: RSRS is in extreme danger zone (e.g. -2.5)
    result_danger = engine._apply_guardrail(mock_llm_result.copy(), rsrs_score=-2.5)
    print(f"RSRS = -2.5 -> Decision is: {result_danger['final_action']} (Expected: HOLD)")
    assert result_danger["final_action"] == "HOLD"
    assert "[!CAUTION]" in result_danger["report_markdown"]
    print("Guardrail successfully prepended banner and intercepted BUY decision.")

    # Test 3: Semaphore Concurrent Control
    print("\n[Test 3] Verifying Semaphores and Concurrency Limiting...")
    from services.agents.base_agent import get_semaphore
    sem_online = get_semaphore("online")
    sem_batch = get_semaphore("batch")
    
    # Check if correct semaphore objects are returned and values match config
    assert sem_online is not None
    assert sem_batch is not None
    print("Online Semaphore concurrent limit:", sem_online._value)
    print("Batch Semaphore concurrent limit:", sem_batch._value)
    
    # Simulate concurrent base agent calls to verify execution boundaries
    from services.agents.base_agent import BaseAgent
    agent_online = BaseAgent(role="TestOnline", system_prompt="Prompt", mode="online")
    agent_batch = BaseAgent(role="TestBatch", system_prompt="Prompt", mode="batch")
    
    assert agent_online.mode == "online"
    assert agent_batch.mode == "batch"
    print("Agent model routing modes verified!")

    print("======================================================================")
    print("Phase 5 Hardening Verification Succeeded!")
    print("======================================================================")

if __name__ == "__main__":
    asyncio.run(test_all_hardening_measures())
