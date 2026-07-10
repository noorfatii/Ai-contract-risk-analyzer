"""
Configuration for the AI-Powered Contract & Legal Document Risk Analyzer.
All secrets/keys are read from environment variables (see .env.example).
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- General ---
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-key-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 1 day

# --- Database ---
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./contract_analyzer.db")

# --- AI Provider ---
# This project uses Google's Gemini API (free tier) for document understanding.
# Get a key from https://aistudio.google.com/apikey
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# --- File Upload ---
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
REPORT_DIR = os.getenv("REPORT_DIR", "./reports")
MAX_FILE_SIZE_MB = 15
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)
