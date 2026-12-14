# -*- coding: utf-8 -*-
"""Dựng chỉ mục vector cho toàn bộ đoạn (mọi phiên bản). Chạy: python scripts/build_index.py"""
import json
import numpy as np
from .. import config
from ..db import db
from .dense import get_embedder

def build() -> bool:
    emb = get_embedder()
    if emb is None:
        print("Không có mô hình embedding (chưa cài sentence-transformers hoặc không tải được mô hình) -> bỏ qua, hệ thống dùng BM25.")
        return False
    with db() as con:
        rows = con.execute("SELECT c.chunk_id, d.title, c.text FROM chunks c JOIN documents d USING(doc_id) ORDER BY c.chunk_id").fetchall()
    vecs = emb.encode_passages([f"{r['title']}. {r['text']}" for r in rows])
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    np.save(config.INDEX_DIR / "embeddings.npy", vecs)
    json.dump([r["chunk_id"] for r in rows], open(config.INDEX_DIR / "chunk_ids.json", "w", encoding="utf-8"))
    print(f"Đã dựng chỉ mục vector: {len(rows)} đoạn, {vecs.shape[1]} chiều ({config.EMBED_MODEL}).")
    return True
