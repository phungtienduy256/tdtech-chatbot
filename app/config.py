# -*- coding: utf-8 -*-
"""Cấu hình chung: đọc từ tệp .env (khóa Groq, tên mô hình, đường dẫn...)."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

def _b(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "co", "có")

DB_PATH = Path(os.getenv("DB_PATH", ROOT / "data" / "tdtech.db"))
RAW_DIR = Path(os.getenv("RAW_DIR", ROOT / "data"))          # file_path trong DB dạng raw/D05_v2.2.pdf
INDEX_DIR = Path(os.getenv("INDEX_DIR", ROOT / "indexes"))

# --- Groq (giao diện tương thích OpenAI) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "40"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "4"))
USE_LLM = _b("USE_LLM", True)                # đặt false để chạy thuần trích xuất (không gọi Groq)

# --- Truy xuất ---
USE_DENSE = os.getenv("USE_DENSE", "auto").strip().lower()   # auto | true | false
EMBED_MODEL = os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-small")
TOP_K = int(os.getenv("TOP_K", "4"))
NO_EVIDENCE_COVERAGE = float(os.getenv("NO_EVIDENCE_COVERAGE", "0.38"))        # ngưỡng khi chạy thuần trích xuất
NO_EVIDENCE_COVERAGE_LLM = float(os.getenv("NO_EVIDENCE_COVERAGE_LLM", "0.25"))  # khi có LLM: nới lỏng, để LLM tự xét đủ căn cứ
RESTRICTED_MIN_COVERAGE = float(os.getenv("RESTRICTED_MIN_COVERAGE", "0.30"))
RESTRICTED_MARGIN = float(os.getenv("RESTRICTED_MARGIN", "0.10"))
HISTORY_TURNS = int(os.getenv("HISTORY_TURNS", "6"))

# --- Bảo mật ---
JWT_SECRET = os.getenv("JWT_SECRET", "doi-khoa-bi-mat-nay-trong-file-env")
JWT_HOURS = int(os.getenv("JWT_HOURS", "8"))
SHOW_DEMO_ACCOUNTS = _b("SHOW_DEMO_ACCOUNTS", True)
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "TDTech@2026")

API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
