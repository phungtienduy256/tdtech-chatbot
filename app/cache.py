# -*- coding: utf-8 -*-
"""Bộ nhớ đệm câu trả lời. Khóa luôn gồm scope_hash (tập nhóm quyền) nên hai người khác quyền không dùng chung kết quả."""
import hashlib, json
from datetime import datetime
from .db import db
from .retrieval.tokenize import syllables

def index_version() -> str:
    with db() as con:
        r = con.execute("SELECT COUNT(*) n, COALESCE(GROUP_CONCAT(version_id||is_current),'') s FROM (SELECT version_id, is_current FROM document_versions ORDER BY version_id)").fetchone()
    return hashlib.sha256(f"{r['n']}{r['s']}".encode()).hexdigest()[:10]

def make_key(scope_hash, standalone, date, llm_on) -> str:
    norm = " ".join(syllables(standalone))
    return hashlib.sha256(f"{scope_hash}|{norm}|{date or ''}|{int(llm_on)}|{index_version()}".encode()).hexdigest()

def get(key, scope_hash):
    with db() as con:
        r = con.execute("SELECT answer FROM answer_cache WHERE cache_key=? AND scope_hash=?", (key, scope_hash)).fetchone()
    return json.loads(r["answer"]) if r else None

def put(key, scope_hash, payload: dict):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO answer_cache (cache_key, scope_hash, answer, citations, created_at) VALUES (?,?,?,?,?)",
                    (key, scope_hash, json.dumps(payload, ensure_ascii=False), None, datetime.now().isoformat(timespec="seconds")))

def clear(scope_hash=None):
    with db() as con:
        con.execute("DELETE FROM answer_cache" + (" WHERE scope_hash=?" if scope_hash else ""), (scope_hash,) if scope_hash else ())
