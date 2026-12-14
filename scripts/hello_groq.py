# -*- coding: utf-8 -*-
"""Kiểm tra khóa Groq và tên mô hình. Chạy: python scripts/hello_groq.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, llm
print("Mô hình đang cấu hình:", config.GROQ_MODEL)
try:
    ms = llm.list_models()
    print(f"Groq trả về {len(ms)} mô hình, ví dụ:", ", ".join(ms[:8]))
    if config.GROQ_MODEL not in ms:
        print("CẢNH BÁO: GROQ_MODEL không có trong danh sách -> hãy sửa trong .env")
    res = llm.chat([{"role": "user", "content": 'Trả lời JSON {"loi_chao": "..."} bằng tiếng Việt, 1 câu chào ngắn.'}], max_tokens=60)
    print("Phản hồi:", res["text"], "| thời gian:", res["latency_ms"], "ms | token:", res["usage"])
except Exception as e:
    print("LỖI:", e)
