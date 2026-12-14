# -*- coding: utf-8 -*-
"""Nạp tài liệu PDF/DOCX/TXT: đọc theo trang, cắt đoạn theo tiêu đề mục, ghi vào CSDL (kèm phiên bản và nhóm quyền)."""
import hashlib, re, shutil
from datetime import date, timedelta
from pathlib import Path
from . import config, cache
from .db import db

HEAD = re.compile(r"^\s*(\d{1,2})\.\s+(\S.*)$")
CLAUSE = re.compile(r"^\s*\d{1,2}\.\d{1,2}\.?\s+")
FOOT = re.compile(r"^(D\d+\s*·\s*v[\d.]+\s*·.*|Trang\s+\d+)$")
META = re.compile(r"^(Mã tài liệu|Phiên bản|Ngày áp dụng|Phòng ban phụ trách|Nhóm được xem|TD Tech – tài liệu giả lập)")

def read_pages(path: Path) -> list[str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return [(p.extract_text() or "") for p in PdfReader(str(path)).pages]
    if ext == ".docx":
        import docx
        d = docx.Document(str(path))
        return ["\n".join(p.text for p in d.paragraphs)]
    if ext == ".txt":
        return path.read_text(encoding="utf-8").split("\f")
    raise ValueError("Chỉ hỗ trợ PDF, DOCX, TXT")

def parse_document(path: Path, title: str | None = None) -> list[dict]:
    """Trả [{page, section_path, text}]. Tài liệu có tiêu đề mục đánh số '1. Tên mục' -> mỗi mục một đoạn;
    tài liệu không có thì cắt theo khối ~120 từ."""
    out = []
    for pno, raw in enumerate(read_pages(path), start=1):
        lines = [l.strip() for l in raw.splitlines() if l.strip() and not FOOT.match(l.strip())]
        # bỏ khối thông tin đầu trang 1 (tiêu đề + bảng thông tin)
        cur, buf = None, []
        def flush():
            if cur and buf:
                out.append({"page": pno, "section_path": f"{cur[0]}. {cur[1]}", "text": cur[1] + ". " + " ".join(buf)})
        for l in lines:
            if META.match(l):
                continue
            m = HEAD.match(l)
            if m and not CLAUSE.match(l):
                flush(); cur, buf = (int(m.group(1)), m.group(2).strip()), []
                continue
            if cur:
                if CLAUSE.match(l):
                    buf.append(CLAUSE.sub("", l)); 
                elif buf:
                    buf[-1] += " " + l           # dòng bị ngắt do xuống dòng
                else:
                    buf.append(l)
        flush()
        if not any(o["page"] == pno for o in out):  # không có tiêu đề: cắt khối
            words = " ".join(lines).split()
            for i in range(0, len(words), 120):
                out.append({"page": pno, "section_path": f"{i // 120 + 1}. Nội dung", "text": "Nội dung. " + " ".join(words[i:i + 120])})
    return out

def ingest_file(src: Path, *, doc_id=None, title=None, doc_type="Tài liệu", dept_id="NS", access_group="ALL",
                owner_contact=None, version="1.0", effective_date=None, make_current=True) -> dict:
    """Thêm tài liệu mới hoặc phiên bản mới. Bản cũ được đặt is_current=0 và hết hiệu lực trước ngày áp dụng của bản mới."""
    src = Path(src)
    effective_date = effective_date or date.today().isoformat()
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    with db() as con:
        if con.execute("SELECT 1 FROM document_versions WHERE sha256=?", (sha,)).fetchone():
            raise ValueError("File này đã được nạp (trùng SHA-256).")
        if doc_id:
            doc = con.execute("SELECT * FROM documents WHERE doc_id=?", (doc_id,)).fetchone()
            if not doc:
                raise ValueError("Không có tài liệu mã " + doc_id)
            if con.execute("SELECT 1 FROM document_versions WHERE doc_id=? AND version=?", (doc_id, version)).fetchone():
                raise ValueError(f"{doc_id} đã có phiên bản {version}.")
            access_group = doc["access_group"]
        else:
            n = con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            doc_id = f"D{n + 1:02d}"
            while con.execute("SELECT 1 FROM documents WHERE doc_id=?", (doc_id,)).fetchone():
                n += 1; doc_id = f"D{n + 1:02d}"
            contact = owner_contact or con.execute("SELECT owner_contact FROM documents WHERE dept_id=? LIMIT 1", (dept_id,)).fetchone()
            contact = contact if isinstance(contact, str) else (contact[0] if contact else "Phòng Nhân sự")
            con.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)", (doc_id, title or src.stem, doc_type, dept_id, access_group, contact, "active", "tu-soan-noi-bo-hoc-tap"))
        dest_name = f"{doc_id}_v{version}{src.suffix.lower()}"
        (config.RAW_DIR / "raw").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, config.RAW_DIR / "raw" / dest_name)
        vid = f"{doc_id}-v{version}"
        if make_current:
            old = con.execute("SELECT version_id, expiry_date FROM document_versions WHERE doc_id=? AND is_current=1", (doc_id,)).fetchall()
            exp = (date.fromisoformat(effective_date) - timedelta(days=1)).isoformat()
            for o in old:
                con.execute("UPDATE document_versions SET is_current=0, expiry_date=COALESCE(NULLIF(expiry_date,''), ?) WHERE version_id=?", (exp, o["version_id"]))
        con.execute("INSERT INTO document_versions (version_id, doc_id, version, effective_date, expiry_date, is_current, file_path, sha256) VALUES (?,?,?,?,?,?,?,?)",
                    (vid, doc_id, version, effective_date, None, 1 if make_current else 0, f"raw/{dest_name}", sha))
        chunks = parse_document(config.RAW_DIR / "raw" / dest_name)
        for i, c in enumerate(chunks, start=1):
            con.execute("INSERT INTO chunks (chunk_id, version_id, doc_id, page_start, page_end, section_path, text, token_count, access_group) VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"{vid}-p{c['page']}-{i}", vid, doc_id, c["page"], c["page"], c["section_path"], c["text"], len(c["text"].split()), access_group))
    cache.clear()
    return {"doc_id": doc_id, "version_id": vid, "chunks": len(chunks)}
