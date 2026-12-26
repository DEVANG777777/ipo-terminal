@echo off
chcp 65001 >nul
title IPO Research Terminal — Blue / White / Black Edition
cd /d "%~dp0backend"

echo ========================================================
echo   IPO RESEARCH TERMINAL (FastAPI + React + Gemini API)
echo ========================================================
echo.
echo [1/2] Server chalu thai rahyu che http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
"C:\Users\HP\AppData\Local\Programs\Python\Python312\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
