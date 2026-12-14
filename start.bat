@echo off
cd /d %~dp0
if not exist ".venv\Scripts\python.exe" (
  echo Khong tim thay .venv\Scripts\python.exe
  echo Hay tao virtual environment va cai dat: python -m venv .venv
  pause
  exit /b 1
)

start "TD Tech - Backend" "%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000
start "TD Tech - Streamlit" "%~dp0.venv\Scripts\python.exe" -m streamlit run ui/streamlit_app.py --server.port 8501
timeout /t 5 >nul
start "" "http://127.0.0.1:8501"
