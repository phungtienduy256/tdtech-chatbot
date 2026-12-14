# -*- coding: utf-8 -*-
"""Kết nối SQLite và nâng cấp lược đồ (thêm cột/bảng cần cho đăng nhập, lịch sử, hàng đợi hỗ trợ)."""
import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

def connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

@contextmanager
def db():
    con = connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()

def _cols(con, table):
    return {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}

def ensure_schema():
    """Chạy an toàn nhiều lần: chỉ thêm những gì còn thiếu."""
    with db() as con:
        for table, col, ddl in [
            ("users", "password_hash", "TEXT"), ("users", "display_name", "TEXT"),
            ("chat_history", "role", "TEXT"), ("chat_history", "created_at", "TEXT"), ("chat_history", "meta", "TEXT"),
            ("answer_cache", "created_at", "TEXT"),
            ("audit_log", "detail", "TEXT"),
        ]:
            if col not in _cols(con, table):
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        con.execute("""CREATE TABLE IF NOT EXISTS support_tickets (
            ticket_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, question TEXT NOT NULL,
            contact TEXT, reason TEXT, status TEXT NOT NULL DEFAULT 'moi', created_at TEXT NOT NULL, note TEXT)""")
        con.execute("CREATE INDEX IF NOT EXISTS ix_hist_session ON chat_history(session_id, user_id, turn_no)")
