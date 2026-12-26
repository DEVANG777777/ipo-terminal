@echo off
chcp 65001 >nul
title IPO Research Terminal — Blue / White / Black Edition
cd /d "%~dp0backend"

echo ========================================================
echo   IPO RESEARCH TERMINAL (FastAPI + React + Gemini API)
echo ========================================================
echo.

set "PY_EXE="
where python >nul 2>nul && set "PY_EXE=python"
if not defined PY_EXE (
    where py >nul 2>nul && set "PY_EXE=py -3"
)
if not defined PY_EXE (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    )
)
if not defined PY_EXE (
    echo [ERROR] Python મળ્યું નથી! મહેરબાની કરીને Python 3.10+ ઇન્સ્ટોલ કરો.
    pause
    exit /b 1
)

echo [1/2] Server chalu thai rahyu che http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
%PY_EXE% -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
