import sys
import os
import json
import logging

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from main import app

# Set up logging to stdout
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_backend_core")

client = TestClient(app)

def test_stock_overview():
    logger.info("=== Testing stock overview endpoint ===")
    try:
        # We try A-share code 600519 (Moutai)
        response = client.get("/api/v1/miaoxiang/stock-overview/600519?include_technical=true&include_sentiment=true")
        logger.info(f"Status Code: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            logger.info("Success! Response structure:")
            logger.info(json.dumps(data, indent=2, ensure_ascii=False)[:1000] + "...")
        else:
            logger.error(f"Failed: {response.text}")
    except Exception as e:
        logger.exception(f"Error testing stock overview: {e}")

def test_vectorized_backtest():
    logger.info("=== Testing vectorized backtest endpoint ===")
    try:
        payload = {
            "stock_code": "600519",
            "strategy_name": "DualResonance_RSRS_Sentiment",
            "start_date": "2025-06-02",
            "end_date": "2026-06-02",
            "initial_capital": 200000,
            "use_real_data": True,
            "include_rsrs": True
        }
        response = client.post("/api/v1/backtest/run", json=payload)
        logger.info(f"Status Code: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            logger.info("Success! Response structure:")
            logger.info(json.dumps(data, indent=2, ensure_ascii=False)[:1000] + "...")
        else:
            logger.error(f"Failed: {response.text}")
    except Exception as e:
        logger.exception(f"Error testing vectorized backtest: {e}")

def test_paper_trading():
    logger.info("=== Testing paper trading endpoints ===")
    try:
        # 1. Get account
        response = client.get("/api/v1/paper_trading/account?account_id=demo_acc_888")
        logger.info(f"Get Account Status Code: {response.status_code}")
        if response.status_code == 200:
            logger.info(f"Account Data: {response.json()}")
        else:
            logger.error(f"Failed Get Account: {response.text}")

        # 2. Get positions
        response = client.get("/api/v1/paper_trading/positions?account_id=demo_acc_888")
        logger.info(f"Get Positions Status Code: {response.status_code}")
        if response.status_code == 200:
            logger.info(f"Positions Data: {response.json()}")
        else:
            logger.error(f"Failed Get Positions: {response.text}")

        # 3. Place order (BUY 100 shares of 600519)
        order_payload = {
            "account_id": "demo_acc_888",
            "stock_code": "600519",
            "action": "BUY",
            "quantity": 100,
            "price": 1500.0
        }
        response = client.post("/api/v1/paper_trading/order", json=order_payload)
        logger.info(f"Place Order Status Code: {response.status_code}")
        if response.status_code == 200:
            logger.info(f"Place Order Data: {response.json()}")
        else:
            logger.error(f"Failed Place Order: {response.text}")
            
        # 4. Get positions again
        response = client.get("/api/v1/paper_trading/positions?account_id=demo_acc_888")
        logger.info(f"Get Positions After Order Status Code: {response.status_code}")
        if response.status_code == 200:
            logger.info(f"Positions Data: {response.json()}")

    except Exception as e:
        logger.exception(f"Error testing paper trading: {e}")

if __name__ == "__main__":
    test_stock_overview()
    print("-" * 60)
    test_vectorized_backtest()
    print("-" * 60)
    test_paper_trading()
