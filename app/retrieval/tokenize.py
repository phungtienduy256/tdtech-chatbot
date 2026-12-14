# -*- coding: utf-8 -*-
"""Tiền xử lý tiếng Việt cho BM25: chữ thường, tách theo âm tiết, bỏ từ dừng (xét TRƯỚC khi bỏ dấu để 'máy' != 'mấy'),
bỏ dấu để gõ không dấu vẫn tìm được, thêm cặp âm tiết liền kề (bigram) để giữ cụm từ như 'nghi_phep'."""
import re, unicodedata

def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

STOP = set("""là của và có không thì được bao nhiêu mấy nào gì ở đâu khi cho tôi mình bạn thế còn vậy này đó ấy nó như sao
hay hoặc cũng sẽ đã đang rất nhưng để mà một các những trên dưới trong từ đến với về hỏi ạ nhé nhỉ vẫn bị cần phải
muốn làm ra vào lên xuống tại theo bằng sau trước lúc lại nữa luôn chỉ chưa hết cả mọi nên""".split())
# dạng không dấu của từ dừng khi người dùng gõ không dấu (chỉ các từ ít nhập nhằng)
STOP_ASCII = set("la cua va khong thi duoc nao gi khi cho toi minh ban nhu sao vay con".split())

def syllables(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))

def content_terms(text: str) -> list[str]:
    out = []
    for w in re.findall(r"\w+", unicodedata.normalize("NFC", text.lower())):
        if w in STOP or (w in STOP_ASCII):
            continue
        out.append(fold(w))
    return out

def tokens(text: str) -> list[str]:
    t = content_terms(text)
    return t + [f"{a}_{b}" for a, b in zip(t, t[1:])]
