@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set FINANCE_PUBLIC_DEMO=0
if not exist ".venv\Scripts\python.exe" (
  echo Missing .venv - see README.md
  pause
  exit /b 1
)
.venv\Scripts\python.exe -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8518/_stcore/health',timeout=2)" 2>nul
if not errorlevel 1 (
  start "" http://127.0.0.1:8518
  exit /b 0
)
.venv\Scripts\python.exe -m streamlit run app.py --server.port 8518 --server.headless false --browser.serverAddress 127.0.0.1
if errorlevel 1 pause
