import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'paper_trading.db')

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 账户表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS accounts (
            account_id TEXT PRIMARY KEY,
            initial_capital REAL,
            available_cash REAL,
            frozen_cash REAL
        )
    ''')
    
    # 持仓表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT,
            stock_code TEXT,
            quantity INTEGER,
            avg_price REAL,
            UNIQUE(account_id, stock_code)
        )
    ''')
    
    # 订单表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT,
            stock_code TEXT,
            action TEXT, -- BUY / SELL
            quantity INTEGER,
            price REAL,
            status TEXT, -- FILLED
            timestamp TEXT
        )
    ''')

    # 复盘日志表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT,
            date TEXT,
            review_text TEXT,
            timestamp TEXT,
            UNIQUE(account_id, date)
        )
    ''')
    
    # 默认初始化一个 Demo 账户
    cursor.execute('SELECT * FROM accounts WHERE account_id = "demo_acc_888"')
    if not cursor.fetchone():
        cursor.execute('''
            INSERT INTO accounts (account_id, initial_capital, available_cash, frozen_cash)
            VALUES ("demo_acc_888", 1000000.0, 1000000.0, 0.0)
        ''')
        
    conn.commit()
    conn.close()

def get_account(account_id: str = "demo_acc_888") -> Dict[str, Any]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM accounts WHERE account_id = ?', (account_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return {}
    return dict(row)

def get_positions(account_id: str = "demo_acc_888") -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM positions WHERE account_id = ? AND quantity > 0', (account_id,))
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(r) for r in rows]

def get_orders(account_id: str = "demo_acc_888", limit: int = 50) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM orders WHERE account_id = ? ORDER BY timestamp DESC LIMIT ?', (account_id, limit))
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(r) for r in rows]

def place_order(account_id: str, stock_code: str, action: str, quantity: int, price: float) -> Dict[str, Any]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # 获取账户
        cursor.execute('SELECT available_cash FROM accounts WHERE account_id = ?', (account_id,))
        acc_row = cursor.fetchone()
        if not acc_row:
            raise Exception("未找到指定的交易账户")
        
        available_cash = acc_row[0]
        total_value = quantity * price
        
        action_zh = "买入" if action == "BUY" else "卖出"
        
        if action == "BUY":
            if available_cash < total_value:
                raise Exception(f"账户资金不足。本次买入共需 {total_value:.2f} 元，当前可用余额为 {available_cash:.2f} 元")
            
            # 扣款
            cursor.execute('UPDATE accounts SET available_cash = available_cash - ? WHERE account_id = ?', (total_value, account_id))
            
            # 更新持仓
            cursor.execute('SELECT quantity, avg_price FROM positions WHERE account_id = ? AND stock_code = ?', (account_id, stock_code))
            pos_row = cursor.fetchone()
            
            if pos_row:
                old_qty, old_avg = pos_row
                new_qty = old_qty + quantity
                new_avg = ((old_qty * old_avg) + total_value) / new_qty
                cursor.execute('UPDATE positions SET quantity = ?, avg_price = ? WHERE account_id = ? AND stock_code = ?', 
                               (new_qty, new_avg, account_id, stock_code))
            else:
                cursor.execute('INSERT INTO positions (account_id, stock_code, quantity, avg_price) VALUES (?, ?, ?, ?)',
                               (account_id, stock_code, quantity, price))
                               
        elif action == "SELL":
            # 检查持仓
            cursor.execute('SELECT quantity, avg_price FROM positions WHERE account_id = ? AND stock_code = ?', (account_id, stock_code))
            pos_row = cursor.fetchone()
            
            if not pos_row or pos_row[0] < quantity:
                raise Exception(f"持仓数量不足。当前可用持仓 {pos_row[0] if pos_row else 0} 股，计划卖出 {quantity} 股")
                
            # 加钱
            cursor.execute('UPDATE accounts SET available_cash = available_cash + ? WHERE account_id = ?', (total_value, account_id))
            
            # 扣减持仓
            old_qty, old_avg = pos_row
            new_qty = old_qty - quantity
            if new_qty == 0:
                cursor.execute('DELETE FROM positions WHERE account_id = ? AND stock_code = ?', (account_id, stock_code))
            else:
                cursor.execute('UPDATE positions SET quantity = ? WHERE account_id = ? AND stock_code = ?', 
                               (new_qty, account_id, stock_code))
        else:
            raise Exception("无效的交易指令（仅支持 BUY 或 SELL）")
            
        # 记录订单
        now_str = datetime.now().isoformat()
        cursor.execute('''
            INSERT INTO orders (account_id, stock_code, action, quantity, price, status, timestamp)
            VALUES (?, ?, ?, ?, ?, "FILLED", ?)
        ''', (account_id, stock_code, action, quantity, price, now_str))
        
        conn.commit()
        return {"status": "success", "message": f"成功以 {price:.2f} 元/股的价格{action_zh} {stock_code} {quantity} 股"}
        
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

# Daily Review Helpers
def get_daily_review(account_id: str = "demo_acc_888", date_str: str = None) -> Dict[str, Any]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    try:
        if date_str:
            cursor.execute('SELECT * FROM daily_reviews WHERE account_id = ? AND date = ?', (account_id, date_str))
        else:
            cursor.execute('SELECT * FROM daily_reviews WHERE account_id = ? ORDER BY date DESC LIMIT 1', (account_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return {}
    except Exception as e:
        logger.error(f"Error fetching daily review: {e}")
        return {}
    finally:
        conn.close()

def save_daily_review(account_id: str, date_str: str, review_text: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    try:
        cursor.execute('''
            INSERT OR REPLACE INTO daily_reviews (account_id, date, review_text, timestamp)
            VALUES (?, ?, ?, ?)
        ''', (account_id, date_str, review_text, now_str))
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Error saving daily review: {e}")
    finally:
        conn.close()

async def run_pre_market_screening(account_id: str = "demo_acc_888") -> Dict[str, Any]:
    """
    早盘9:15前运行的快速风险筛查条件单触发器
    """
    logger.info(f"Starting pre-market risk screening for account: {account_id}")
    positions = get_positions(account_id)
    if not positions:
        logger.info("No active positions to screen.")
        return {"status": "success", "message": "No active positions found."}

    from services.agents.guba_sentiment_agent import GubaSentimentAgent
    from services.agents.decision_agent import DecisionAgent
    
    sent_agent = GubaSentimentAgent()
    decision_agent = DecisionAgent()
    
    alerts_triggered = []
    
    for pos in positions:
        stock_code = pos["stock_code"]
        qty = pos["quantity"]
        
        # 1. 股吧舆情分析
        try:
            sent_res = await sent_agent.run_analysis(stock_code)
            risk_level = sent_res.get("sentiment_metrics", {}).get("risk_level", "green")
            warnings = sent_res.get("sentiment_metrics", {}).get("risk_warnings", [])
        except Exception as e:
            logger.warning(f"Failed to run sentiment analysis for {stock_code}: {e}")
            risk_level = "green"
            warnings = []
            
        # 2. 模拟竞价异常检测
        has_anomaly = False
        if risk_level == "red" or len(warnings) > 0:
            has_anomaly = True
            
        if risk_level == "red" or has_anomaly:
            logger.warning(f"Risk flagged for {stock_code}! Risk Level: {risk_level}, Warnings: {warnings}")
            
            # 3. 终审决策层会审
            try:
                tech_res = {"report": "技术面出现盘前异常竞价，均线多周期承压。"}
                fund_res = {"report": "基本面处于常规状态，暂无未公开重大利空。"}
                
                decision_res = await decision_agent.run_decision(
                    stock_code=stock_code,
                    tech_result=tech_res,
                    fund_result=fund_res,
                    sent_result=sent_res,
                    skills_result=[{"name": "EmergencyRiskScreening", "condition": "GubaRedWarning or PreMarketAnomaly"}]
                )
                
                final_action = decision_res.get("final_action", "HOLD")
                if final_action == "SELL" or risk_level == "red":
                    # 4. 触发斩仓 (取当前均价或K线最新价)
                    latest_price = pos["avg_price"]
                    from collectors.eastmoney_api import MarketDataCollector
                    collector = MarketDataCollector()
                    try:
                        kline_code = stock_code
                        if '.' not in kline_code:
                            kline_code = f"{kline_code}.{'SH' if kline_code.startswith(('6','9')) else 'SZ'}"
                        klines = collector.get_daily_kline(stock_code=kline_code, limit=1)
                        if klines:
                            latest_price = klines[-1].get("close_price") or klines[-1].get("close") or latest_price
                    except Exception as e:
                        logger.warning(f"Could not fetch live price for emergency sell, using avg price: {e}")
                    
                    sell_res = place_order(
                        account_id=account_id,
                        stock_code=stock_code,
                        action="SELL",
                        quantity=qty,
                        price=latest_price
                    )
                    
                    log_msg = f"紧急斩仓已执行: 卖出 {qty} 股 {stock_code}，成交价 {latest_price} 元。结果: {sell_res.get('message')}"
                    logger.warning(log_msg)
                    alerts_triggered.append(log_msg)
            except Exception as e:
                logger.error(f"Failed to execute emergency decision for {stock_code}: {e}", exc_info=True)
                
    return {
        "status": "success",
        "timestamp": datetime.now().isoformat(),
        "alerts_triggered": alerts_triggered
    }

async def run_post_market_review(account_id: str = "demo_acc_888") -> Dict[str, Any]:
    """
    盘后15:30运行的自动大模型复盘日志生成器
    """
    logger.info(f"Generating post-market review log for account: {account_id}")
    acc = get_account(account_id)
    if not acc:
        return {"status": "error", "message": "Account not found"}
        
    positions = get_positions(account_id)
    orders = get_orders(account_id, limit=20)
    
    # 估算总资产
    pos_value = sum([p['quantity'] * p['avg_price'] for p in positions])
    total_asset = acc['available_cash'] + pos_value
    total_pnl = total_asset - acc['initial_capital']
    total_pnl_pct = (total_pnl / acc['initial_capital']) * 100
    
    # 1. 抓取今日A股大盘走势
    macro_trend = "今日大盘呈现窄幅震荡，成交量有所萎缩，板块轮动加快，主力资金表现谨慎。"
    from collectors.miaoxiang_client import MiaoXiangClient
    client = MiaoXiangClient()
    if client.is_available:
        try:
            mx_res = client.query("今天A股大盘走势如何，成交量多少")
            if mx_res.success:
                macro_trend = mx_res.data.get("summary") or mx_res.raw_response.get("data", {}).get("answer", macro_trend)
        except Exception as e:
            logger.warning(f"Failed to fetch A-share macro trend via MiaoXiang: {e}")
            
    # 2. 调用大模型生成高度拟人化的主观复盘交易日志
    from services.agents.decision_agent import DecisionAgent
    decision_agent = DecisionAgent()
    
    positions_str = json.dumps(positions, ensure_ascii=False)
    orders_str = ""
    for o in orders:
        if o.get("timestamp", "")[:10] == datetime.now().strftime("%Y-%m-%d"):
            orders_str += f"- {o['action']} {o['quantity']}股 {o['stock_code']} 于单价 {o['price']} 元.\n"
            
    if not orders_str:
        orders_str = "无交易发生"
        
    prompt = (
        f"你是一个经验丰富的A股私募基金交易经理。请根据今天的市场状况和用户的模拟盘持仓盈亏，撰写一份高度生动、拟人化的主观复盘交易日志。\n\n"
        f"【今日大盘宏观走势】\n{macro_trend}\n\n"
        f"【用户模拟账户今日数据】\n"
        f"- 总资产: {total_asset:.2f} 元\n"
        f"- 可用现金: {acc['available_cash']:.2f} 元\n"
        f"- 累计盈亏: {total_pnl:.2f} 元\n"
        f"- 累计回报率: {total_pnl_pct:.2f}%\n"
        f"- 用户持仓详情: {positions_str}\n"
        f"- 用户今日交易记录: \n{orders_str}\n\n"
        f"请严格按以下要求撰写：\n"
        f"1. 语言必须高度拟人化，富有投资经理的视角（例如：'今日大盘缩量震荡，虽然我们仓位整体平稳，但我对主力博弈情绪依然保持警惕...'）。\n"
        f"2. 指出持仓变化或空仓的合理性，评估潜在风险。\n"
        f"3. 字数严格限制在 120-220 字以内。\n"
        f"4. 报告只返回纯文本文段，绝对不要带 ``` 包装，也不要返回任何 HTML 结构。"
    )
    
    try:
        review_text = await decision_agent.call_llm(prompt)
        review_text = review_text.strip()
    except Exception as e:
        logger.error(f"Failed to generate review text via LLM: {e}")
        review_text = f"【系统盘后自动复盘】今日模拟盘运行平稳。持仓总市值约 {pos_value:.2f} 元，今日大盘走势：{macro_trend}。本系统已就绪，期待明日表现。"
        
    # 3. 写入数据库
    today_date = datetime.now().strftime("%Y-%m-%d")
    save_daily_review(account_id, today_date, review_text)
    
    return {
        "status": "success",
        "date": today_date,
        "review": review_text
    }

# Initialize upon module import
init_db()
