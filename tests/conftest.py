"""Chạy kiểm thử trên BẢN SAO của cơ sở dữ liệu để không làm bẩn dữ liệu thật."""
import os, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp(prefix="tdtech_test_"))
shutil.copy(ROOT / "data" / "tdtech.db", tmp / "tdtech.db")
shutil.copytree(ROOT / "data" / "raw", tmp / "raw")
os.environ.update(DB_PATH=str(tmp / "tdtech.db"), RAW_DIR=str(tmp), INDEX_DIR=str(tmp / "indexes"), USE_LLM="false", USE_DENSE="false")
