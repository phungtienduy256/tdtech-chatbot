# -*- coding: utf-8 -*-
"""Nhật ký truy cập: ghi cả lần được phép và bị từ chối."""
import json
from datetime import datetime
from .db import db

def log(user_id, action, doc_id=None, allowed=True, **detail):
    with db() as con:
        con.execute("INSERT INTO audit_log (user_id, action, doc_id, allowed, ts, detail) VALUES (?,?,?,?,?,?)",
                    (user_id, action, doc_id, 1 if allowed else 0, datetime.now().isoformat(timespec="seconds"),
                     json.dumps(detail, ensure_ascii=False) if detail else None))
