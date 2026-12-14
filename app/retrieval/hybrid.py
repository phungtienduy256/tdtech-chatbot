# -*- coding: utf-8 -*-
"""Bộ truy xuất: BM25 (+ vector nếu có) trên kho được phép, trộn bằng Reciprocal Rank Fusion."""
from .bm25 import BM25

def rrf(rank_lists, k=60):
    sc = {}
    for lst in rank_lists:
        for r, cid in enumerate(lst):
            sc[cid] = sc.get(cid, 0.0) + 1.0 / (k + r + 1)
    return sc

class Retriever:
    def __init__(self, pool, dense=None):
        self.pool = pool
        self.by_id = {c["chunk_id"]: c for c in pool}
        self.bm25 = BM25([c["title"] + ". " + c["text"] for c in pool]) if pool else None
        self.dense = dense

    def search(self, query, k=4, mode="hybrid"):
        """mode: 'bm25' | 'dense' | 'hybrid'. Trả danh sách hit đã sắp xếp: {chunk, bm25, coverage, dense, score}."""
        if not self.pool:
            return []
        bm = self.bm25.scores(query)
        cov = self.bm25.coverage(query)
        n = len(self.pool)
        bm_order = sorted(range(n), key=lambda i: -bm[i])
        dsc = {}
        use_dense = self.dense is not None and mode in ("dense", "hybrid")
        if use_dense:
            dsc = dict(self.dense.search(query, [c["chunk_id"] for c in self.pool], k=20))
        lists = []
        if mode in ("bm25", "hybrid") or not use_dense:
            lists.append([self.pool[i]["chunk_id"] for i in bm_order[:20] if bm[i] > 0])
        if use_dense:
            lists.append([c for c, _ in sorted(dsc.items(), key=lambda x: -x[1])])
        fused = rrf(lists)
        idx = {c["chunk_id"]: i for i, c in enumerate(self.pool)}
        ranked = sorted(fused, key=lambda c: (-fused[c], -bm[idx[c]]))
        hits = []
        for cid in ranked[: max(k, 1)]:
            i = idx[cid]
            hits.append(dict(chunk=self.pool[i], bm25=bm[i], coverage=cov[i], dense=dsc.get(cid), score=fused[cid]))
        return hits

    def best_coverage(self, query):
        return max(self.bm25.coverage(query), default=0.0) if self.pool else 0.0
