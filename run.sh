#!/usr/bin/env bash
# One-command local runner: starts backend + frontend together.
# Usage: ./run.sh

set -e

if [ ! -f ".env" ]; then
    echo "No .env file found. Creating one from .env.example..."
    cp .env.example .env
    echo ""
    echo "IMPORTANT: Open .env and set your GOOGLE_API_KEY before using AI features."
    echo ""
fi

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "Installing/updating dependencies..."
pip install -q -r requirements.txt

echo "Starting backend (FastAPI) on http://localhost:8000 ..."
uvicorn backend.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

sleep 2

echo "Starting frontend (Streamlit) on http://localhost:8501 ..."
streamlit run frontend/app.py &
FRONTEND_PID=$!

echo ""
echo "App is running:"
echo "  Frontend: http://localhost:8501"
echo "  Backend API docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop both servers."

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null" EXIT
wait
