#!/bin/bash
# ============================================
# Docker容器启动脚本
# 根据环境变量自动选择运行模式
# ============================================

set -e

echo "=========================================="
echo "东方财富智能投研系统 v2.0"
echo "=========================================="

# 等待依赖服务就绪
echo "检查数据库连接..."
until python -c "
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
import os

async def check():
    url = os.environ.get('DATABASE_URL', '')
    if not url:
        print('DATABASE_URL未设置')
        return False
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        await conn.execute(text('SELECT 1'))
    await engine.dispose()
    return True

asyncio.run(check())
"; do
  echo "数据库尚未就绪，5秒后重试..."
  sleep 5
done
echo "数据库连接成功"

# 等待Redis
echo "检查Redis连接..."
until redis-cli -h redis ping 2>/dev/null; do
  echo "Redis尚未就绪，3秒后重试..."
  sleep 3
done
echo "Redis连接成功"

# 数据库迁移检查（首次启动）
if [ "$APP_ENV" = "production" ]; then
    echo " 执行数据库迁移..."
    alembic upgrade head || echo "迁移失败，继续启动..."
fi

# 创建日志目录
mkdir -p /app/logs /app/data

# 启动服务（根据传入的CMD参数）
exec "$@"
