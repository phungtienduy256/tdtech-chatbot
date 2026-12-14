# -*- coding: utf-8 -*-
"""Quản lý hội thoại nhiều lượt: nhận diện câu nối tiếp, ghép câu làm rõ, đọc ngày trong câu hỏi."""
import re
from datetime import date, timedelta
from .retrieval.tokenize import fold, content_terms

_CUE_START = re.compile(r"^(con|the con|vay|vay con|va|neu|thi|roi|the|nhu vay|tuong tu|ngoai ra|ben canh do)\b")
_ANAPHORA = re.compile(r"\b(do|nay|no|ay|kia|tren|nhu vay|tuong tu|hai loai|ca hai)\b")
_HISTREF = re.compile(r"(nhac lai|tra loi lai|noi lai|lap lai).*(cau|lan truoc|dau tien|vua roi|tren)|(cau hoi|cau tra loi|lan truoc|vua roi) (dau tien|truoc|truoc do|vua roi)|\blan truoc\b")

def anaphora_cue(q: str) -> bool:
    f = fold(q).strip()
    return bool(_CUE_START.search(f) or (len(content_terms(q)) <= 6 and _ANAPHORA.search(f)))

def history_reference(q: str):
    """Trả 'first' | 'last' | None: người dùng bảo nhắc lại/trả lời lại câu trước?"""
    f = fold(q)
    if not _HISTREF.search(f):
        return None
    return "first" if "dau tien" in f else "last"

def combine(prev: str, q: str) -> str:
    return f"{prev.rstrip('?. ')}. {q}"

def last_user(history):
    for m in reversed(history or []):
        if m["role"] == "user":
            return m
    return None

def parse_date(text: str, today: date | None = None) -> str | None:
    """Đọc mốc thời gian trong câu hỏi: 'ngày 20/2/2026', 'tháng 4/2026', 'trước tháng 5/2026', 'năm 2025'.
    Trả 'YYYY-MM-DD' hoặc None (nghĩa là dùng phiên bản hiện hành)."""
    today = today or date.today()
    f = fold(text)
    try:
        m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d\d)\b", f)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        m = re.search(r"(truoc\s+)?thang\s+(\d{1,2})\s*(?:/|nam\s+)\s*(20\d\d)", f)
        if m:
            d = date(int(m.group(3)), int(m.group(2)), 1)
            return (d - timedelta(days=1)).isoformat() if m.group(1) else d.replace(day=15).isoformat()
        m = re.search(r"\bnam\s+(20\d\d)\b", f)
        if m and int(m.group(1)) < today.year:
            return date(int(m.group(1)), 6, 30).isoformat()
    except ValueError:
        return None
    return None
