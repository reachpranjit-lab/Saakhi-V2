@echo off
REM =====================================================
REM   Saakhi — Launcher
REM =====================================================

if not exist .venv (
    echo [X] Virtual environment missing. Run setup.bat first.
    pause
    exit /b 1
)

if not exist .env (
    echo [X] .env file missing. Run setup.bat and fill your keys.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
python main.py
pause
