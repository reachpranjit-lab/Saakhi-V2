@echo off
REM =====================================================
REM   Sakhi — First-time Setup (Windows)
REM =====================================================

echo.
echo  ============================================
echo   Sakhi Setup  -  your empathetic companion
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
    echo  [OK] .env created. run.bat will ask for your Gemini key if needed.
    echo.
)

echo.
echo  [OK] Setup complete. Run 'run.bat' to start Sakhi.
echo.
pause
