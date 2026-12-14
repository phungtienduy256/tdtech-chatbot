# -*- coding: utf-8 -*-
"""Backend FastAPI. Chạy: uvicorn app.main:app --reload --port 8000   (tài liệu API: http://localhost:8000/docs)"""
import shutil, tempfile, time
from datetime import datetime
from pathlib import Path
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from . import audit, cache, config, llm, service
from .db import db, ensure_schema
from .ingest import ingest_file
from .permissions import allowed_groups, can_open_version, scope_hash, user_roles
from .schemas import *
from .security import create_token, decode_token, hash_password, verify_password

app = FastAPI(title="TD Tech – Trợ lý tài liệu nội bộ", version="1.0")
bearer = HTTPBearer(auto_error=False)
ensure_schema()
_fails: dict[str, list[float]] = {}          # chống dò mật khẩu: tối đa 5 lần sai / 60 giây / tên đăng nhập

def _user_dict(con, row):
    roles = user_roles(con, row["user_id"])
    return {"user_id": row["user_id"], "username": row["username"], "display_name": row["display_name"] or row["username"],
            "dept_id": row["dept_id"], "roles": roles, "status": row["status"]}

def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    """Vai trò lấy từ CSDL theo user_id trong token ở MỖI yêu cầu - không tin bất cứ thứ gì client tự khai."""
    if not cred:
        raise HTTPException(401, "Chưa đăng nhập")
    uid = decode_token(cred.credentials)
    if not uid:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn")
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        if not row or row["status"] != "active":
            raise HTTPException(401, "Tài khoản không tồn tại hoặc đã bị khóa")
        return _user_dict(con, row)

def admin_user(user: dict = Depends(current_user)) -> dict:
    if "ADMIN" not in user["roles"]:
        audit.log(user["user_id"], "admin_forbidden", None, False)
        raise HTTPException(403, "Chỉ quản trị viên được dùng chức năng này")
    return user

# ---------------- hệ thống ----------------
@app.get("/health")
def health():
    return {"ok": True, **service.engine().status()}

# ---------------- đăng nhập ----------------
@app.post("/auth/login")
def login(body: LoginIn):
    now = time.time()
    fl = [t for t in _fails.get(body.username, []) if now - t < 60]
    if len(fl) >= 5:
        raise HTTPException(429, "Sai quá nhiều lần, vui lòng thử lại sau 1 phút")
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (body.username,)).fetchone()
        ok = bool(row) and row["status"] == "active" and verify_password(body.password, row["password_hash"])
        if not ok:
            _fails[body.username] = fl + [now]
            audit.log(row["user_id"] if row else None, "login_failed", None, False, username=body.username[:40])
            raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
        user = _user_dict(con, row)
    _fails.pop(body.username, None)
    audit.log(user["user_id"], "login", None, True)
    return {"token": create_token(user["user_id"]), "user": {**user, "allowed_groups": allowed_groups(user["roles"])}}

@app.get("/me")
def me(user: dict = Depends(current_user)):
    return {**user, "allowed_groups": allowed_groups(user["roles"]), "scope": scope_hash(user["roles"])}

# ---------------- trò chuyện ----------------
@app.post("/chat")
def chat(body: ChatIn, user: dict = Depends(current_user)):
    try:
        return service.chat(user, body.message.strip(), body.session_id, body.query_date)
    except service.SessionForbidden:
        raise HTTPException(403, "Phiên trò chuyện này không thuộc về bạn")

@app.get("/sessions")
def sessions(user: dict = Depends(current_user)):
    return service.list_sessions(user)

@app.get("/sessions/{session_id}/messages")
def session_messages(session_id: str, user: dict = Depends(current_user)):
    msgs = service.session_messages(user, session_id)
    if not msgs:
        raise HTTPException(404, "Không tìm thấy phiên trò chuyện")
    return msgs

@app.delete("/sessions/{session_id}")
def delete_session(session_id: str, user: dict = Depends(current_user)):
    service.delete_session(user, session_id)
    return {"ok": True}

# ---------------- mở file / xem trang (kiểm tra quyền lần nữa) ----------------
def _file_path(version_id):
    with db() as con:
        r = con.execute("SELECT file_path FROM document_versions WHERE version_id=?", (version_id,)).fetchone()
    p = (config.RAW_DIR / r["file_path"]).resolve()
    if not str(p).startswith(str(config.RAW_DIR.resolve())) or not p.exists():
        raise HTTPException(404, "Không tìm thấy file")
    return p

@app.get("/files/{version_id}")
def open_file(version_id: str, user: dict = Depends(current_user)):
    ok, doc_id = can_open_version(user["roles"], version_id)
    if not ok:
        audit.log(user["user_id"], "open_file_denied", doc_id, False, version=version_id)
        # trả 404 cho cả "không tồn tại" lẫn "không có quyền" để không lộ sự tồn tại của tài liệu
        raise HTTPException(404, "Không tìm thấy tài liệu hoặc bạn không có quyền mở")
    audit.log(user["user_id"], "open_file", doc_id, True, version=version_id)
    p = _file_path(version_id)
    return FileResponse(p, filename=p.name, media_type="application/pdf" if p.suffix == ".pdf" else "application/octet-stream")

@app.get("/files/{version_id}/pages/{page}")
def page_text(version_id: str, page: int, user: dict = Depends(current_user)):
    ok, doc_id = can_open_version(user["roles"], version_id)
    if not ok:
        audit.log(user["user_id"], "open_page_denied", doc_id, False, version=version_id)
        raise HTTPException(404, "Không tìm thấy tài liệu hoặc bạn không có quyền mở")
    with db() as con:
        rows = con.execute("SELECT section_path, text FROM chunks WHERE version_id=? AND page_start<=? AND page_end>=? ORDER BY chunk_id", (version_id, page, page)).fetchall()
    if not rows:
        raise HTTPException(404, "Không có nội dung ở trang này")
    audit.log(user["user_id"], "open_page", doc_id, True, version=version_id, page=page)
    return {"version_id": version_id, "page": page, "sections": [dict(r) for r in rows]}

# ---------------- hàng đợi hỗ trợ giả lập ----------------
@app.post("/tickets")
def create_ticket(body: TicketIn, user: dict = Depends(current_user)):
    return {"ticket_id": service.create_ticket(user, body.question, body.contact, body.reason)}

@app.get("/tickets")
def my_tickets(user: dict = Depends(current_user)):
    return service.my_tickets(user)

# ---------------- quản trị ----------------
@app.get("/admin/users")
def admin_users(_: dict = Depends(admin_user)):
    with db() as con:
        return [{**{k: r[k] for k in ("user_id", "username", "display_name", "dept_id", "status")}, "roles": user_roles(con, r["user_id"])}
                for r in con.execute("SELECT * FROM users ORDER BY user_id")]

@app.post("/admin/users")
def admin_new_user(body: NewUserIn, admin: dict = Depends(admin_user)):
    with db() as con:
        valid = {r["role_id"] for r in con.execute("SELECT role_id FROM roles")}
        if not set(body.roles) <= valid:
            raise HTTPException(400, "Vai trò không hợp lệ")
        if con.execute("SELECT 1 FROM users WHERE username=?", (body.username,)).fetchone():
            raise HTTPException(409, "Tên đăng nhập đã tồn tại")
        uid = "u%03d" % (con.execute("SELECT COUNT(*) FROM users").fetchone()[0] + 1)
        while con.execute("SELECT 1 FROM users WHERE user_id=?", (uid,)).fetchone():
            uid = "u%03d" % (int(uid[1:]) + 1)
        con.execute("INSERT INTO users (user_id, username, dept_id, role_ids, status, password_hash, display_name) VALUES (?,?,?,?,?,?,?)",
                    (uid, body.username, body.dept_id, ";".join(body.roles), "active", hash_password(body.password), body.display_name))
        for r in body.roles:
            con.execute("INSERT INTO user_roles VALUES (?,?)", (uid, r))
    audit.log(admin["user_id"], "admin_user_created", None, True, target=uid)
    return {"user_id": uid}

@app.put("/admin/users/{user_id}/roles")
def admin_set_roles(user_id: str, body: RolesIn, admin: dict = Depends(admin_user)):
    with db() as con:
        valid = {r["role_id"] for r in con.execute("SELECT role_id FROM roles")}
        if not set(body.roles) <= valid:
            raise HTTPException(400, "Vai trò không hợp lệ")
        if not con.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone():
            raise HTTPException(404, "Không có người dùng này")
        con.execute("DELETE FROM user_roles WHERE user_id=?", (user_id,))
        for r in body.roles:
            con.execute("INSERT INTO user_roles VALUES (?,?)", (user_id, r))
        con.execute("UPDATE users SET role_ids=? WHERE user_id=?", (";".join(body.roles), user_id))
    audit.log(admin["user_id"], "admin_roles_changed", None, True, target=user_id, roles=body.roles)
    return {"ok": True}      # phạm vi quyền đổi -> lịch sử/cache cũ không còn khớp scope_hash nên tự động không được dùng

@app.put("/admin/users/{user_id}/password")
def admin_password(user_id: str, body: PasswordIn, admin: dict = Depends(admin_user)):
    with db() as con:
        con.execute("UPDATE users SET password_hash=? WHERE user_id=?", (hash_password(body.password), user_id))
    audit.log(admin["user_id"], "admin_password_reset", None, True, target=user_id)
    return {"ok": True}

@app.put("/admin/users/{user_id}/status")
def admin_status(user_id: str, body: StatusIn, admin: dict = Depends(admin_user)):
    if user_id == admin["user_id"]:
        raise HTTPException(400, "Không thể tự khóa tài khoản của mình")
    with db() as con:
        con.execute("UPDATE users SET status=? WHERE user_id=?", (body.status, user_id))
    audit.log(admin["user_id"], "admin_status_changed", None, True, target=user_id, status=body.status)
    return {"ok": True}

@app.get("/admin/documents")
def admin_documents(_: dict = Depends(admin_user)):
    """Chỉ trả siêu dữ liệu (quản lý nguồn), không trả nội dung tài liệu."""
    with db() as con:
        return [dict(r) for r in con.execute("""SELECT d.doc_id, d.title, d.doc_type, d.dept_id, d.access_group, v.version, v.effective_date, v.expiry_date, v.is_current
                                                FROM documents d JOIN document_versions v USING(doc_id) ORDER BY d.doc_id, v.effective_date DESC""")]

@app.post("/admin/documents")
async def admin_upload(file: UploadFile = File(...), doc_id: str = Form(""), title: str = Form(""), doc_type: str = Form("Tài liệu"),
                       dept_id: str = Form("NS"), access_group: str = Form("ALL"), version: str = Form("1.0"),
                       effective_date: str = Form(""), admin: dict = Depends(admin_user)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf", ".docx", ".txt"):
        raise HTTPException(400, "Chỉ nhận PDF, DOCX hoặc TXT")
    with db() as con:
        if access_group not in {r["access_group"] for r in con.execute("SELECT DISTINCT access_group FROM permission_matrix")}:
            raise HTTPException(400, "Nhóm quyền không hợp lệ")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp); tmp_path = tmp.name
    try:
        r = ingest_file(Path(tmp_path), doc_id=doc_id or None, title=title or Path(file.filename).stem, doc_type=doc_type,
                        dept_id=dept_id, access_group=access_group, version=version, effective_date=effective_date or None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    try:
        from .retrieval.indexer import build
        build()
    except Exception:
        pass
    service.reload_engine()
    audit.log(admin["user_id"], "admin_document_uploaded", r["doc_id"], True, version=version)
    return r

@app.get("/admin/audit")
def admin_audit(limit: int = 200, denied_only: bool = False, _: dict = Depends(admin_user)):
    with db() as con:
        sql = "SELECT log_id, user_id, action, doc_id, allowed, ts, detail FROM audit_log " + ("WHERE allowed=0 " if denied_only else "") + "ORDER BY log_id DESC LIMIT ?"
        return [dict(r) for r in con.execute(sql, (min(limit, 1000),))]

@app.get("/admin/tickets")
def admin_tickets(_: dict = Depends(admin_user)):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM support_tickets ORDER BY ticket_id DESC")]

@app.put("/admin/tickets/{ticket_id}")
def admin_ticket_update(ticket_id: int, body: TicketUpdateIn, admin: dict = Depends(admin_user)):
    with db() as con:
        con.execute("UPDATE support_tickets SET status=?, note=? WHERE ticket_id=?", (body.status, body.note, ticket_id))
    audit.log(admin["user_id"], "admin_ticket_updated", None, True, ticket=ticket_id)
    return {"ok": True}

@app.get("/admin/stats")
def admin_stats(_: dict = Depends(admin_user)):
    with db() as con:
        c = lambda q: con.execute(q).fetchone()[0]
        return {"users": c("SELECT COUNT(*) FROM users"), "documents": c("SELECT COUNT(*) FROM documents"), "versions": c("SELECT COUNT(*) FROM document_versions"),
                "chunks": c("SELECT COUNT(*) FROM chunks"), "chat_messages": c("SELECT COUNT(*) FROM chat_history"),
                "denied_events": c("SELECT COUNT(*) FROM audit_log WHERE allowed=0"), "tickets_open": c("SELECT COUNT(*) FROM support_tickets WHERE status<>'da_xong'"),
                "llm": llm.STATS, "engine": service.engine().status()}

@app.delete("/admin/cache")
def admin_clear_cache(_: dict = Depends(admin_user)):
    cache.clear()
    return {"ok": True}
