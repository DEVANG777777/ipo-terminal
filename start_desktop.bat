@echo off
title IPO Research Terminal (Desktop App)
cd /d "%~dp0"

set "PYW_EXE="
where pythonw >nul 2>nul && set "PYW_EXE=pythonw"
if not defined PYW_EXE (
  where pyw >nul 2>nul && set "PYW_EXE=pyw"
)
if not defined PYW_EXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" (
  set "PYW_EXE=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
)
if not defined PYW_EXE (
  echo [ERROR] Python (pythonw.exe) not found. Please install Python 3.10+.
  pause
  exit /b 1
)

if /I "%PYW_EXE%"=="pyw" (
  start "" pyw -3 "%~dp0desktop_app.py"
) else (
  start "" "%PYW_EXE%" "%~dp0desktop_app.py"
)
exit /b 0
