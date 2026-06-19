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
            raise Exception("Account not found")
        
        available_cash = acc_row[0]
        total_value = quantity * price
        
        if action == "BUY":
            if available_cash < total_value:
                raise Exception(f"Insufficient funds. Need {total_value}, have {available_cash}")
            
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
                raise Exception("Insufficient position quantity")
                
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
            raise Exception("Invalid action")
            
        # 记录订单
        now_str = datetime.now().isoformat()
        cursor.execute('''
            INSERT INTO orders (account_id, stock_code, action, quantity, price, status, timestamp)
            VALUES (?, ?, ?, ?, ?, "FILLED", ?)
        ''', (account_id, stock_code, action, quantity, price, now_str))
        
        conn.commit()
        return {"status": "success", "message": f"{action} {quantity} shares of {stock_code} at {price}"}
        
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

# Initialize upon module import
init_db()
