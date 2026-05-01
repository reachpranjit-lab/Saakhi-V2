@echo off
REM =====================================================
REM   Saakhi — First-time Setup (Windows)
REM =====================================================

echo.
echo  ============================================
echo   Saakhi Setup  -  your empathetic companion
echo  ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [X] Python not found. Install Python 3.10+ from https://python.org
    pause
    exit /b 1
)

if not exist .venv (
    echo [*] Creating virtual environment...
    python -m venv .venv
)

echo [*] Activating virtual environment...
call .venv\Scripts\activate.bat

echo [*] Upgrading pip...
python -m pip install --upgrade pip

echo [*] Installing dependencies (this may take a few minutes)...
pip install -r requirements.txt

if not exist .env (
    echo [*] Creating .env from template...
    copy .env.example .env >nul
    echo.
    echo  !!  Open .env and fill your API keys before running run.bat
    echo.
)

echo.
echo  [OK] Setup complete. Run 'run.bat' to start Saakhi.
echo.
pause
