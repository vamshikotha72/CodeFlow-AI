import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "codeflow")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
DATA_DIR = Path(os.getenv("DATA_DIR", "./data")).resolve()
MAX_ZIP_MB = int(os.getenv("MAX_ZIP_MB", "50"))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

SKIP_DIRS = {
    ".git", "node_modules", "venv", ".venv", "env", "__pycache__", "dist", "build",
    ".next", ".nuxt", "target", ".idea", ".vscode", ".pytest_cache", ".mypy_cache",
    "coverage", "__MACOSX", ".gradle", "vendor", "site-packages",
}
