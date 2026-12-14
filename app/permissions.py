# -*- coding: utf-8 -*-
"""Phân quyền: vai trò -> nhóm tài liệu được đọc. Mọi quyết định dựa trên bảng permission_matrix."""
import hashlib
from .db import db

def user_roles(con, user_id):
    rows = con.execute("SELECT role_id FROM user_roles WHERE user_id=?", (user_id,)).fetchall()
    return sorted({r["role_id"] for r in rows})

def allowed_groups(roles, con=None, need="can_read"):
    """Các access_group mà tập vai trò này được phép (đọc / mở file / trích dẫn)."""
    assert need in ("can_read", "can_open_file", "can_cite")
    if not roles:
        return []
    def _q(c):
        marks = ",".join("?" * len(roles))
        return sorted({r["access_group"] for r in c.execute(
            f"SELECT access_group FROM permission_matrix WHERE {need}=1 AND role_id IN ({marks})", list(roles))})
    if con is not None:
        return _q(con)
    with db() as c:
        return _q(c)

def scope_hash(roles) -> str:
    """Mã băm của TẬP NHÓM ĐƯỢC ĐỌC. Dùng làm một phần khóa cache và để gắn lịch sử."""
    return hashlib.sha256("|".join(allowed_groups(roles)).encode()).hexdigest()[:16]

def can_open_version(roles, version_id) -> tuple[bool, str | None]:
    """(được phép?, doc_id). Kiểm tra cả khi mở file trực tiếp."""
    with db() as con:
        row = con.execute("""SELECT d.doc_id, d.access_group FROM document_versions v
                             JOIN documents d USING(doc_id) WHERE v.version_id=?""", (version_id,)).fetchone()
        if not row:
            return False, None
        return row["access_group"] in allowed_groups(roles, con, "can_open_file"), row["doc_id"]

def load_pool(roles, date=None, restricted=False):
    """Kho đoạn văn của lượt hỏi.
    restricted=False: chỉ các đoạn người dùng ĐƯỢC ĐỌC, đúng phiên bản (hiện hành hoặc theo ngày).
    restricted=True : các đoạn KHÔNG được đọc - chỉ dùng cho phép so khớp nội bộ để chọn mẫu từ chối,
                      kết quả không bao giờ đưa vào prompt/câu trả lời/trích dẫn."""
    with db() as con:
        groups = allowed_groups(roles, con)
        marks = ",".join("?" * len(groups)) or "''"
        op = "NOT IN" if restricted else "IN"
        if date:
            ver, extra = "v.effective_date <= ? AND (v.expiry_date IS NULL OR v.expiry_date = '' OR v.expiry_date >= ?)", [date, date]
        else:
            ver, extra = "v.is_current = 1", []
        sql = f"""SELECT c.chunk_id, c.version_id, c.doc_id, c.page_start, c.page_end, c.section_path, c.text, c.access_group,
                         d.title, d.owner_contact, d.doc_type, v.version, v.effective_date, v.expiry_date
                  FROM chunks c JOIN document_versions v USING(version_id) JOIN documents d ON d.doc_id=c.doc_id
                  WHERE {ver} AND c.access_group {op} ({marks})"""
        return [dict(r) for r in con.execute(sql, extra + list(groups))]
