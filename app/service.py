# -*- coding: utf-8 -*-
"""Nghiệp vụ trò chuyện có lưu trữ: phiên, lịch sử (tách theo người dùng + phạm vi quyền), cache, nhật ký, hàng đợi hỗ trợ."""
import json, uuid, threading
from datetime import datetime
from . import audit, config
from .db import db
from .permissions import scope_hash
from .rag import Engine

_engine = None
_lock = threading.Lock()
def engine() -> Engine:
    global _engine
    with _lock:
        if _engine is None:
            _engine = Engine()
        return _engine

def reload_engine():
    global _engine
    with _lock:
        _engine = None

class SessionForbidden(Exception):
    pass

def _now(): return datetime.now().isoformat(timespec="seconds")

def get_history(con, session_id, user_id, scope):
    """Chỉ lấy lượt của ĐÚNG người dùng và ĐÚNG phạm vi quyền hiện tại."""
    rows = con.execute("""SELECT role, content, meta FROM chat_history WHERE session_id=? AND user_id=? AND scope_hash=?
                          ORDER BY turn_no DESC LIMIT ?""", (session_id, user_id, scope, config.HISTORY_TURNS * 2)).fetchall()
    return [{"role": r["role"], "content": r["content"], "meta": json.loads(r["meta"]) if r["meta"] else {}} for r in reversed(rows)]

def _append(con, sid, uid, scope, role, content, meta):
    n = con.execute("SELECT COALESCE(MAX(turn_no),0)+1 FROM chat_history WHERE session_id=?", (sid,)).fetchone()[0]
    con.execute("INSERT INTO chat_history (session_id, user_id, turn_no, content, scope_hash, role, created_at, meta) VALUES (?,?,?,?,?,?,?,?)",
                (sid, uid, n, content, scope, role, _now(), json.dumps(meta, ensure_ascii=False)))

def chat(user: dict, message: str, session_id: str | None = None, query_date: str | None = None) -> dict:
    roles, uid = user["roles"], user["user_id"]
    scope = scope_hash(roles)
    with db() as con:
        if session_id:
            owner = con.execute("SELECT user_id FROM chat_history WHERE session_id=? LIMIT 1", (session_id,)).fetchone()
            if owner and owner["user_id"] != uid:
                audit.log(uid, "session_forbidden", None, False, session=session_id)
                raise SessionForbidden()
        else:
            session_id = uuid.uuid4().hex[:12]
        history = get_history(con, session_id, uid, scope)
    res = engine().respond(roles, message, history, query_date, use_cache=True)
    internal = res.pop("internal", {})
    with db() as con:
        _append(con, session_id, uid, scope, "user", message, {"standalone": res["standalone_query"]})
        _append(con, session_id, uid, scope, "assistant", res["answer"],
                {"behavior": res["behavior"], "standalone": res["standalone_query"], "citations": res["citations"],
                 "contact": res["contact"], "clarify_question": res["clarify_question"], "query_date": res["query_date"]})
    detail = {"behavior": res["behavior"], "q": message[:120], "from_cache": res.get("from_cache", False), "llm": bool(res["llm"]["used"])}
    if res["behavior"] == "DENY":
        audit.log(uid, "chat_denied", internal.get("restricted_doc"), False, **detail)
    else:
        audit.log(uid, "chat", (res["citations"][0]["doc_id"] if res["citations"] else None), True, **detail)
    res["session_id"] = session_id
    return res

def list_sessions(user):
    scope = scope_hash(user["roles"])
    with db() as con:
        rows = con.execute("""SELECT session_id, MIN(created_at) started, MAX(created_at) last, COUNT(*) n,
                  (SELECT content FROM chat_history h2 WHERE h2.session_id=h.session_id AND h2.user_id=h.user_id AND h2.scope_hash=h.scope_hash
                   AND h2.role='user' ORDER BY turn_no LIMIT 1) title
                FROM chat_history h WHERE user_id=? AND scope_hash=? GROUP BY session_id ORDER BY last DESC LIMIT 30""",
                (user["user_id"], scope)).fetchall()
    return [dict(r) for r in rows]

def session_messages(user, session_id):
    scope = scope_hash(user["roles"])
    with db() as con:
        rows = con.execute("SELECT role, content, meta, created_at FROM chat_history WHERE session_id=? AND user_id=? AND scope_hash=? ORDER BY turn_no",
                           (session_id, user["user_id"], scope)).fetchall()
    return [{"role": r["role"], "content": r["content"], "meta": json.loads(r["meta"]) if r["meta"] else {}, "created_at": r["created_at"]} for r in rows]

def delete_session(user, session_id):
    with db() as con:
        con.execute("DELETE FROM chat_history WHERE session_id=? AND user_id=?", (session_id, user["user_id"]))

def create_ticket(user, question, contact=None, reason=None):
    with db() as con:
        cur = con.execute("INSERT INTO support_tickets (user_id, question, contact, reason, status, created_at) VALUES (?,?,?,?, 'moi', ?)",
                          (user["user_id"], question, contact, reason, _now()))
        tid = cur.lastrowid
    audit.log(user["user_id"], "ticket_created", None, True, ticket=tid)
    return tid

def my_tickets(user):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT ticket_id, question, contact, status, created_at, note FROM support_tickets WHERE user_id=? ORDER BY ticket_id DESC", (user["user_id"],))]
