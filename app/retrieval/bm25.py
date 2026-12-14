# -*- coding: utf-8 -*-
"""BM25 tự cài (không phụ thuộc thư viện ngoài). Chỉ mục được dựng trên KHO ĐƯỢC PHÉP của từng lượt hỏi,
nên thống kê IDF không chứa thông tin của tài liệu bị cấm."""
import math
from collections import Counter
from .tokenize import tokens, content_terms

class BM25:
    def __init__(self, texts, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(t)) for t in texts]
        self.uni = [set(content_terms(t)) for t in texts]
        self.len = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 1.0
        self.N = len(texts)
        self.df = Counter()
        for d in self.docs:
            self.df.update(d.keys())
        self.udf = Counter()
        for u in self.uni:
            self.udf.update(u)

    def idf(self, term, unigram=False):
        df = (self.udf if unigram else self.df).get(term, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def scores(self, query):
        q = tokens(query)
        out = []
        for d, L in zip(self.docs, self.len):
            s = 0.0
            for t in q:
                f = d.get(t, 0)
                if f:
                    s += self.idf(t) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * L / self.avg))
            out.append(s)
        return out

    def coverage(self, query):
        """Tỉ lệ (có trọng số IDF) các từ khóa của câu hỏi xuất hiện trong từng đoạn. 0..1.
        Từ không hề có trong kho vẫn tính vào mẫu số, nên câu hỏi ngoài phạm vi có điểm thấp."""
        q = list(dict.fromkeys(content_terms(query)))
        if not q:
            return [0.0] * self.N
        w = {t: self.idf(t, unigram=True) for t in q}
        tot = sum(w.values()) or 1.0
        return [sum(w[t] for t in q if t in u) / tot for u in self.uni]
