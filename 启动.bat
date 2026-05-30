@echo off
chcp 65001 >nul

cd /d "E:\E_Nancy\mytest\myrag"

echo 正在停止旧进程...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8501 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 2 /nobreak >nul

echo 正在启动 Streamlit...
call conda activate myrag-py310
streamlit run app.py --server.port 8501

pause
