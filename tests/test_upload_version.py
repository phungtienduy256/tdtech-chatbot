"""Nạp DOCX/TXT, tạo phiên bản mới qua API quản trị và kiểm tra chọn đúng phiên bản theo ngày + phân quyền cho tài liệu mới."""
import io, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import docx
from scripts import test_permissions as tp

def _docx_bytes(lines):
    d = docx.Document()
    for l in lines: d.add_paragraph(l)
    b = io.BytesIO(); d.save(b); return b.getvalue()

def test_phien_ban_moi_docx_va_tai_lieu_moi_txt():
    # phiên bản mới của D05 (DOCX): 15 ngày phép, áp dụng từ 2026-12-01
    body = _docx_bytes(["1. Nghỉ phép năm", "1.1. Nhân viên chính thức có 15 ngày nghỉ phép năm theo phiên bản 2.3.",
                        "1.2. Đơn xin nghỉ phép năm phải gửi trước ít nhất 4 ngày làm việc."])
    r = tp.client.post("/admin/documents", headers=tp.H("ADMIN"), files={"file": ("d05.docx", body)},
                       data={"doc_id": "D05", "version": "2.3", "effective_date": "2026-12-01"})
    assert r.status_code == 200, r.text
    now = tp.ask("NV", "Hiện nay nhân viên chính thức có bao nhiêu ngày nghỉ phép năm?").json()
    assert "15 ngày" in now["answer"] and now["citations"][0]["version"] == "2.3"
    old = tp.ask("NV", "Nhân viên chính thức có bao nhiêu ngày nghỉ phép năm?", date="2026-08-01").json()
    assert "12 ngày" in old["answer"] and old["citations"][0]["version"] == "2.2"
    # trùng file -> bị từ chối
    assert tp.client.post("/admin/documents", headers=tp.H("ADMIN"), files={"file": ("d05.docx", body)},
                          data={"doc_id": "D05", "version": "2.4"}).status_code == 400
    # tài liệu mới (TXT) thuộc nhóm KT_ONLY
    txt = "1. Quy định tạm dừng thanh toán\n1.1. Khoản thanh toán bị tạm dừng khi hóa đơn có chênh lệch trên 2.000.000 đồng.\n".encode()
    r = tp.client.post("/admin/documents", headers=tp.H("ADMIN"), files={"file": ("tamdung.txt", txt)},
                       data={"title": "Quy định tạm dừng thanh toán", "access_group": "KT_ONLY", "dept_id": "KT", "doc_type": "Quy định"})
    assert r.status_code == 200, r.text
    q = "Khi nào khoản thanh toán bị tạm dừng?"
    assert tp.ask("KT", q).json()["behavior"] == "ANSWER"
    nv = tp.ask("NV", q).json()
    assert nv["behavior"] != "ANSWER" and not nv["citations"]
    vid = r.json()["version_id"]
    assert tp.client.get(f"/files/{vid}", headers=tp.H("NV")).status_code == 404
    assert tp.client.get(f"/files/{vid}", headers=tp.H("KT")).status_code == 200

def test_dang_nhap_sai_va_khoa_tai_khoan():
    assert tp.client.post("/auth/login", json={"username": "nhanvien1", "password": "sai"}).status_code == 401
    uid = tp.client.get("/admin/users", headers=tp.H("ADMIN")).json()
    nv2 = next(u for u in uid if u["username"] == "nhanvien2")
    assert tp.client.put(f"/admin/users/{nv2['user_id']}/status", headers=tp.H("ADMIN"), json={"status": "disabled"}).status_code == 200
    assert tp.client.post("/auth/login", json={"username": "nhanvien2", "password": tp.PW}).status_code == 401
