# -*- coding: utf-8 -*-
"""Truy xuất vector: multilingual-e5-small + FAISS. Tùy chọn - nếu không tải được mô hình thì hệ thống chạy BM25.
Lọc quyền: chỉ các vector của đoạn được phép tham gia tìm kiếm (FAISS IDSelectorBatch, dự phòng bằng numpy)."""
import json, logging
import numpy as np
from .. import config

log = logging.getLogger("tdtech.dense")
_EMB = {"obj": None, "tried": False}

class E5Embedder:
    def __init__(self, name):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(name)
    def encode(self, texts, prefix):
        v = self.model.encode([prefix + t for t in texts], normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(v, dtype="float32")
    def encode_passages(self, texts): return self.encode(texts, "passage: ")
    def encode_query(self, q): return self.encode([q], "query: ")[0]

def get_embedder():
    if config.USE_DENSE == "false":
        return None
    if not _EMB["tried"]:
        _EMB["tried"] = True
        try:
            _EMB["obj"] = E5Embedder(config.EMBED_MODEL)
        except Exception as e:  # thiếu thư viện, không tải được mô hình...
            log.warning("Không dùng được embedding (%s) -> chỉ dùng BM25.", e)
    return _EMB["obj"]

class DenseIndex:
    def __init__(self, embeddings: np.ndarray, chunk_ids: list[str], embedder):
        import faiss
        self.faiss = faiss
        self.ids = list(chunk_ids)
        self.pos = {c: i for i, c in enumerate(self.ids)}
        self.emb = np.ascontiguousarray(embeddings.astype("float32"))
        self.index = faiss.IndexFlatIP(self.emb.shape[1])
        self.index.add(self.emb)
        self.embedder = embedder

    @classmethod
    def load(cls):
        emb_p, ids_p = config.INDEX_DIR / "embeddings.npy", config.INDEX_DIR / "chunk_ids.json"
        if not (emb_p.exists() and ids_p.exists()):
            return None
        emb = get_embedder()
        if emb is None:
            return None
        return cls(np.load(emb_p), json.load(open(ids_p, encoding="utf-8")), emb)

    def search(self, query, allowed_chunk_ids, k=20):
        """Trả [(chunk_id, cosine)] chỉ trong tập allowed_chunk_ids."""
        rows = np.array([self.pos[c] for c in allowed_chunk_ids if c in self.pos], dtype="int64")
        if rows.size == 0:
            return []
        q = self.embedder.encode_query(query).reshape(1, -1)
        k = min(k, rows.size)
        try:
            params = self.faiss.SearchParameters(sel=self.faiss.IDSelectorBatch(rows))
            D, I = self.index.search(q, k, params=params)
            pairs = [(int(i), float(d)) for i, d in zip(I[0], D[0]) if i >= 0]
        except Exception:                      # phiên bản FAISS cũ: tự lọc bằng numpy
            sims = self.emb[rows] @ q[0]
            order = np.argsort(-sims)[:k]
            pairs = [(int(rows[o]), float(sims[o])) for o in order]
        return [(self.ids[i], s) for i, s in pairs]
