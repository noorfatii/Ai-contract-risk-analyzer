@echo off
REM One-command local runner for Windows: starts backend + frontend together.
REM Usage: run.bat

IF NOT EXIST ".env" (
    echo No .env file found. Creating one from .env.example...
    copy .env.example .env
    echo.
    echo IMPORTANT: Open .env and set your GOOGLE_API_KEY before using AI features.
    echo.
)

IF NOT EXIST "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

call venv\Scripts\activate.bat

echo Installing/updating dependencies...
pip install -q -r requirements.txt

echo Starting backend (FastAPI) on http://localhost:8000 ...
start "Backend" cmd /k uvicorn backend.main:app --host 0.0.0.0 --port 8000

timeout /t 3 /nobreak > NUL

echo Starting frontend (Streamlit) on http://localhost:8501 ...
start "Frontend" cmd /k streamlit run frontend/app.py

echo.
echo App is running:
echo   Frontend: http://localhost:8501
echo   Backend API docs: http://localhost:8000/docs
echo.
echo Close the two new windows to stop the servers.
pause
