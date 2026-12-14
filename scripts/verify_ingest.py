# -*- coding: utf-8 -*-
"""Nạp lại toàn bộ PDF trong data/raw và so với bảng chunks (kiểm tra bước nạp tài liệu). Chạy: python scripts/verify_ingest.py"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config
from app.db import db
from app.ingest import parse_document
norm = lambda s: re.sub(r"\s+", " ", s).strip()
bad = tot = 0
with db() as con:
    for v in con.execute("SELECT version_id, file_path FROM document_versions ORDER BY version_id").fetchall():
        parsed = parse_document(config.RAW_DIR / v["file_path"])
        db_chunks = con.execute("SELECT page_start, section_path, text FROM chunks WHERE version_id=? ORDER BY page_start, chunk_id", (v["version_id"],)).fetchall()
        tot += 1
        ok = len(parsed) == len(db_chunks) and all(p["page"] == c["page_start"] and norm(p["text"]) == norm(c["text"]) for p, c in zip(parsed, db_chunks))
        if not ok:
            bad += 1; print("KHÁC:", v["version_id"], len(parsed), len(db_chunks))
print(f"Đã kiểm {tot} phiên bản, khác biệt: {bad}")
