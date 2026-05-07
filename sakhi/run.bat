@echo off
REM =====================================================
REM   Sakhi - One-click Launcher
REM =====================================================

if not exist .venv (
    echo [*] First run detected. Starting setup...
    call setup.bat
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

call .venv\Scripts\activate.bat

python scripts\ensure_env.py
if errorlevel 1 (
    pause
    exit /b 1
)

python main.py
pause
