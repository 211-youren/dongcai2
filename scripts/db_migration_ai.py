"""
Database migration script to add AI signals columns to stock_klines table.
"""

import sys
import os
import asyncio
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

async def migrate():
    from infrastructure.database.connection_pool import db_manager
    
    print("Connecting to database...")
    await db_manager.init_db()
    
    async with db_manager.get_session() as session:
        print("Checking/Adding AI signal columns to stock_klines table...")
        try:
            # Alter table to add ai_signal
            await session.execute(text("ALTER TABLE stock_klines ADD COLUMN IF NOT EXISTS ai_signal VARCHAR(10);"))
            # Alter table to add ai_confidence
            await session.execute(text("ALTER TABLE stock_klines ADD COLUMN IF NOT EXISTS ai_confidence DOUBLE PRECISION;"))
            await session.commit()
            print("Migration successful! Added columns 'ai_signal' and 'ai_confidence' to stock_klines.")
        except Exception as e:
            print(f"Migration error: {e}")
            await session.rollback()
    
    await db_manager.close()

if __name__ == "__main__":
    asyncio.run(migrate())
