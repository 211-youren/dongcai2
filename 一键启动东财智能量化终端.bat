@echo off
title [东方财富] 智能量化投研终端 一键启动引擎
color 0B

echo =======================================================
echo     东方财富 Cyber-Quant 终端 (极致版)
echo     数据源: 东方财富 / 妙想大模型实时直连
echo =======================================================
echo.

:: 1. 检查 Python 依赖
echo [*] 正在启动底层量化数据计算与大模型代理引擎 (FastAPI)...
start "Quant Backend Server (Python)" cmd /c "python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload"

:: 2. 等待 3 秒确保后端启动
timeout /t 3 /nobreak >nul

:: 3. 检查 npm 依赖
echo [*] 正在启动前端沉浸式高维交互终端 (Vite + React)...
if not exist "frontend\node_modules" (
    echo [!] 首次启动，正在安装前端组件...
    cd frontend
    call npm install
    cd ..
)

:: 4. 启动前端并打开浏览器
start "Cyber-Quant Frontend (Node.js)" cmd /c "cd frontend && npm run dev"
timeout /t 3 /nobreak >nul
start http://localhost:5173

echo.
echo =======================================================
echo   [!] 系统核心引擎已全部点火！
echo   [!] 请在浏览器中访问: http://localhost:5173
echo   [!] 请勿关闭此命令窗口或弹出的其他黑色窗口
echo =======================================================
echo.
pause
