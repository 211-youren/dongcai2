# ============================================
# 东方财富智能投研系统 - Docker镜像构建
# 基于Python 3.11 + FastAPI + Celery
# ============================================

FROM python:3.11-slim

LABEL maintainer="dongfangcaifu-quant-system"
LABEL description="Enterprise-grade quantitative analysis platform for Eastmoney data"

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 安装系统依赖（TA-Lib需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装TA-Lib技术分析库
RUN wget -q https://github.com/ta-lib/ta-lib/releases/download/v0.4.0/ta-lib-0.4.0-src.tar.gz \
    && tar -xzf ta-lib-0.4.0-src.tar.gz \
    && cd ta-lib-0.4.0 \
    && ./configure --prefix=/usr \
    && make -j$(nproc) \
    && make install \
    && cd .. \
    && rm -rf ta-lib-0.4.0*

# 设置工作目录
WORKDIR /app

# 先复制依赖文件（利用Docker缓存层优化）
COPY requirements.txt .

# 安装Python依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY . .

# 创建日志目录
RUN mkdir -p /app/logs /app/data

# 暴露端口（FastAPI + Flower监控）
EXPOSE 8000 5555

# 数据卷挂载点
VOLUME ["/app/logs", "/app/data"]

# 启动脚本
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
