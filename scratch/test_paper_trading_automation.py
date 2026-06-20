import sys
import os
import json
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app
from services.paper_trading_service import get_account, get_positions, get_orders, place_order

client = TestClient(app)

def test_paper_trading_automation():
    print("======================================================================")
    print("Testing Paper Trading Automation Flow")
    print("======================================================================")

    # 1. Check account info
    print("\n[Step 1] Fetching paper trading account info...")
    response = client.get("/api/v1/paper_trading/account")
    print(f"Status Code: {response.status_code}")
    account_data = response.json()
    print("Account Data:", json.dumps(account_data, indent=2, ensure_ascii=False))
    assert account_data["status"] == "success"
    assert "total_asset" in account_data["data"]

    # 2. Place a mock order to buy 100 shares of Moutai (600519) to ensure we have a position
    print("\n[Step 2] Placing buy order for 600519 (Moutai)...")
    order_payload = {
        "account_id": "demo_acc_888",
        "stock_code": "600519",
        "action": "BUY",
        "quantity": 100,
        "price": 1600.00
    }
    response = client.post("/api/v1/paper_trading/order", json=order_payload)
    print(f"Status Code: {response.status_code}")
    order_res = response.json()
    print("Order Response:", json.dumps(order_res, indent=2, ensure_ascii=False))
    # It might fail if funds are insufficient or it might succeed, we handle both cases gracefully
    is_order_filled = order_res.get("status") == "success"
    
    # 3. Check positions
    print("\n[Step 3] Fetching positions...")
    response = client.get("/api/v1/paper_trading/positions")
    positions_data = response.json()
    print("Positions:", json.dumps(positions_data, indent=2, ensure_ascii=False))
    assert positions_data["status"] == "success"

    # 4. Trigger Pre-market risk screening (Simulated)
    print("\n[Step 4] Triggering Pre-market risk screening...")
    response = client.post("/api/v1/paper_trading/pre-market-trigger")
    print(f"Status Code: {response.status_code}")
    screening_res = response.json()
    print("Screening Results:", json.dumps(screening_res, indent=2, ensure_ascii=False))
    assert screening_res["status"] == "success"

    # 5. Trigger Post-market review log generation
    print("\n[Step 5] Triggering Post-market daily review generation...")
    response = client.post("/api/v1/paper_trading/post-market-trigger")
    print(f"Status Code: {response.status_code}")
    review_res = response.json()
    print("Review Generation Results:", json.dumps(review_res, indent=2, ensure_ascii=False))
    assert review_res["status"] == "success"

    # 6. Retrieve the review log
    print("\n[Step 6] Fetching the latest daily review log...")
    response = client.get("/api/v1/paper_trading/review")
    print(f"Status Code: {response.status_code}")
    fetch_review_res = response.json()
    print("Daily Review Log:\n", json.dumps(fetch_review_res, indent=2, ensure_ascii=False))
    assert fetch_review_res["status"] == "success"
    print("======================================================================")
    print("Paper Trading Automation Test Succeeded!")
    print("======================================================================")

if __name__ == "__main__":
    test_paper_trading_automation()
