"""Kiểm thử logic lọc quyền của truy xuất vector (FAISS) bằng bộ nhúng giả - không cần tải mô hình."""
import sys, hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.permissions import load_pool
from app.retrieval.dense import DenseIndex
from app.retrieval.hybrid import Retriever
from app.retrieval.tokenize import content_terms

class FakeEmbedder:
    """Vector 'túi từ' băm 256 chiều, chuẩn hóa - đủ để thử logic tìm kiếm."""
    def _v(self, text):
        v = np.zeros(256, dtype="float32")
        for t in content_terms(text):
            v[int(hashlib.md5(t.encode()).hexdigest(), 16) % 256] += 1
        n = np.linalg.norm(v); return v / n if n else v
    def encode_passages(self, texts): return np.stack([self._v(t) for t in texts])
    def encode_query(self, q): return self._v(q)

def build():
    allp = load_pool(["BGD"])                       # BGD thấy mọi đoạn hiện hành
    emb = FakeEmbedder()
    return DenseIndex(emb.encode_passages([c["text"] for c in allp]), [c["chunk_id"] for c in allp], emb), allp

def test_vector_chi_tim_trong_kho_duoc_phep():
    idx, allp = build()
    q = "Chênh lệch số liệu bao nhiêu thì phải giải trình bằng văn bản?"          # khớp D35 (chỉ KT/BGD)
    pool_nv = load_pool(["NV"])
    res = idx.search(q, [c["chunk_id"] for c in pool_nv], k=10)
    assert res and all(cid in {c["chunk_id"] for c in pool_nv} for cid, _ in res)
    assert not any(cid.startswith("D35") for cid, _ in res)
    res_all = idx.search(q, [c["chunk_id"] for c in allp], k=3)
    assert res_all[0][0].startswith("D35")          # còn BGD thì thấy

def test_hybrid_ket_hop_va_loc_quyen():
    idx, _ = build()
    r = Retriever(load_pool(["NV"]), idx)
    hits = r.search("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?", k=3, mode="hybrid")
    assert hits and hits[0]["dense"] is not None and hits[0]["chunk"]["doc_id"] in ("D05", "D06", "D23")
    assert all(h["chunk"]["access_group"] == "ALL" for h in hits)
