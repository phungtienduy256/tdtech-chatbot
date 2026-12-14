# -*- coding: utf-8 -*-
"""Dựng chỉ mục vector (multilingual-e5-small + FAISS). BM25 không cần dựng trước vì được tạo theo từng lượt hỏi.
Lần đầu chạy sẽ tải mô hình (~470 MB). Chạy: python scripts/build_index.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.retrieval.indexer import build
build()
