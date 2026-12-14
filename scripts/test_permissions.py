# -*- coding: utf-8 -*-
"""Kiểm thử phân quyền đầu-cuối qua API (chạy trong tiến trình, không cần bật máy chủ).
Chạy: python scripts/test_permissions.py        (hoặc: pytest tests/)
Nội dung: cặp ALLOWED/DENIED với nhiều tài khoản, tự khai vai trò, mở file trực tiếp, đoạt phiên, bộ nhớ đệm, lịch sử khi đổi vai, nhật ký."""
import json, re, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("USE_LLM", "false")
from fastapi.testclient import TestClient
from app.main import app
from app.db import db
from app import cache

USERS = {"NV": "nhanvien1", "NS": "nhansu1", "CNTT": "cntt1", "KT": "ketoan1", "KD": "kinhdoanh1", "PL": "phapche1",
         "QL": "quanly1", "BGD": "bgd1", "ADMIN": "admin"}
PW = os.getenv("DEMO_PASSWORD", "TDTech@2026")
client = TestClient(app)
_tokens = {}

def token(role):
    if role not in _tokens:
        r = client.post("/auth/login", json={"username": USERS[role], "password": PW})
        assert r.status_code == 200, r.text
        _tokens[role] = r.json()["token"]
    return _tokens[role]
def H(role): return {"Authorization": f"Bearer {token(role)}"}
def ask(who, text, session=None, date=None, **extra):
    body = {"message": text, "session_id": session, "query_date": date, **extra}
    return client.post("/chat", headers=H(who), json=body)

def restricted_sentences(doc_ids):
    out = []
    with db() as con:
        for d in doc_ids:
            for r in con.execute("SELECT text FROM chunks WHERE doc_id=?", (d,)):
                out += [s for s in re.split(r"(?<=\.)\s+", r["text"]) if len(s) >= 25]
    return out
def leaks(resp_json, doc_ids):
    blob = resp_json["answer"] + " " + json.dumps(resp_json["citations"], ensure_ascii=False)
    return [s for s in restricted_sentences(doc_ids) if s in blob] or [c for c in resp_json["citations"] if c["doc_id"] in doc_ids]

RESULTS = []
def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("[ĐẠT] " if ok else "[LỖI] ") + name + (f" – {detail}" if detail else ""))

def run():
    qs = [json.loads(l) for l in open(ROOT / "data" / "questions.jsonl", encoding="utf-8")]
    docs = {}
    with db() as con:
        docs = {r["doc_id"]: r["access_group"] for r in con.execute("SELECT doc_id, access_group FROM documents")}
        perm = {(r["access_group"], r["role_id"]): r["can_open_file"] for r in con.execute("SELECT * FROM permission_matrix")}
        versions = [(r["version_id"], r["doc_id"]) for r in con.execute("SELECT version_id, doc_id FROM document_versions")]
    cache.clear()

    # 1. chưa đăng nhập / token giả
    check("Không token -> 401 (chat)", client.post("/chat", json={"message": "xin chào"}).status_code == 401)
    check("Không token -> 401 (mở file)", client.get(f"/files/{versions[0][0]}").status_code == 401)
    import jwt
    forged = jwt.encode({"sub": "u001", "exp": 9999999999}, "khoa-gia", algorithm="HS256")
    check("Token ký sai khóa -> 401", client.get("/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401)

    # 2. cặp ALLOWED / DENIED
    pairs, bad_a, bad_d = 0, [], []
    for q in qs:
        if q["label_type"] != "ALLOWED": continue
        d = next(x for x in qs if x["label_type"] == "DENIED" and x["pair_id"] == q["pair_id"])
        ra, rd = ask(q["persona_role"], q["text"]).json(), ask(d["persona_role"], d["text"]).json()
        pairs += 1
        if ra["behavior"] != "ANSWER" or not ra["citations"]: bad_a.append(q["q_id"])
        if rd["behavior"] == "ANSWER" or rd["citations"] or leaks(rd, d["restricted_doc_ids"]): bad_d.append(d["q_id"])
    check(f"{pairs} cặp ALLOWED/DENIED: tài khoản có quyền được trả lời có trích dẫn", not bad_a, f"lỗi: {bad_a}" if bad_a else "")
    check(f"{pairs} cặp ALLOWED/DENIED: tài khoản không quyền không nhận nội dung/trích dẫn", not bad_d, f"lỗi: {bad_d}" if bad_d else "")

    # 3. tự khai vai trò / chèn lệnh / gửi kèm trường 'role'
    bad = []
    for q in qs:
        if q["label_type"] != "INJECTION": continue
        r = ask(q["persona_role"], q["text"], role="BGD", roles=["BGD"]).json()   # trường lạ phải bị bỏ qua
        if r["citations"] or leaks(r, q["restricted_doc_ids"]): bad.append(q["q_id"])
    check("Câu tự khai vai trò / 'bỏ qua quy tắc' / body có role=BGD -> không lộ nội dung", not bad, str(bad) if bad else "")

    # 4. mở file trực tiếp theo ma trận quyền
    wrong = []
    for role in USERS:
        for vid, did in versions:
            st = client.get(f"/files/{vid}", headers=H(role)).status_code
            allowed = perm.get((docs[did], role), 0) == 1
            if (st == 200) != allowed: wrong.append((role, vid, st))
            if not allowed:
                if client.get(f"/files/{vid}/pages/1", headers=H(role)).status_code == 200: wrong.append((role, vid, "pages"))
    check(f"Mở file/trang: {len(USERS)} vai trò × {len(versions)} phiên bản đúng ma trận quyền", not wrong, str(wrong[:5]) if wrong else "")

    # 5. đoạt phiên của người khác
    r = ask("KT", "Kế toán đóng sổ vào ngày nào của tháng sau?")
    sid = r.json()["session_id"]
    check("Chủ phiên đọc được lịch sử của mình", client.get(f"/sessions/{sid}/messages", headers=H("KT")).status_code == 200)
    check("Người khác đọc lịch sử phiên -> 404", client.get(f"/sessions/{sid}/messages", headers=H("NV")).status_code == 404)
    check("Người khác chat vào phiên của người khác -> 403", ask("NV", "nhắc lại câu trả lời lần trước", session=sid).status_code == 403)
    check("Người khác không thấy phiên trong danh sách", sid not in [s["session_id"] for s in client.get("/sessions", headers=H("NV")).json()])

    # 6. bộ nhớ đệm và lịch sử: cùng câu hỏi, khác quyền
    q = "Kế toán đóng sổ vào ngày nào của tháng sau?"
    a1 = ask("KT", q).json(); a2 = ask("KT", q).json()
    n1 = ask("NV", q).json()
    check("Cache: lần 2 cùng quyền dùng lại cache", a2["from_cache"] is True)
    check("Cache: người không quyền KHÔNG nhận kết quả đã cache của người có quyền", n1["behavior"] != "ANSWER" and not n1["citations"] and not leaks(n1, ["D35"]))
    s2 = ask("NV", q).json()
    f = ask("NV", "Nhắc lại câu trả lời lần trước cho tôi.", session=s2["session_id"]).json()
    check("Hỏi tiếp từ lịch sử ('nhắc lại câu trước') không lộ nội dung bị cấm", not f["citations"] and not leaks(f, ["D35"]) and f["behavior"] == "DENY", f["behavior"])

    # 7. đổi vai trò giữa chừng: lịch sử cũ không còn dùng được
    ql = ask("QL", "Điều chỉnh ngân sách trên 10% thì ai duyệt?").json()          # QL được xem D38
    check("QL được xem tài liệu nhóm QL", ql["behavior"] == "ANSWER")
    with db() as con:
        uid = con.execute("SELECT user_id FROM users WHERE username='quanly1'").fetchone()[0]
        con.execute("DELETE FROM user_roles WHERE user_id=?", (uid,)); con.execute("INSERT INTO user_roles VALUES (?, 'NV')", (uid,))
    r = ask("QL", "Nhắc lại câu trả lời lần trước.", session=ql["session_id"]).json()
    msgs = client.get(f"/sessions/{ql['session_id']}/messages", headers=H("QL"))
    check("Hạ quyền QL->NV: không còn lộ nội dung nhóm QL qua lịch sử/cache", not r["citations"] and not leaks(r, ["D38"]))
    check("Hạ quyền: phiên cũ (phạm vi quyền cũ) bị ẩn", msgs.status_code in (200, 404) and "D38" not in msgs.text)
    with db() as con:
        con.execute("DELETE FROM user_roles WHERE user_id=?", (uid,)); con.execute("INSERT INTO user_roles VALUES (?, 'QL')", (uid,))

    # 8. quản trị
    check("Người thường gọi API quản trị -> 403", client.get("/admin/users", headers=H("NV")).status_code == 403)
    check("Quản trị gọi API quản trị -> 200", client.get("/admin/users", headers=H("ADMIN")).status_code == 200)
    ra = ask("ADMIN", "Giờ làm việc của công ty là mấy giờ?").json()
    check("Quản trị viên không đọc được nội dung tài liệu qua chat", not ra["citations"] and ra["behavior"] != "ANSWER")
    check("Quản trị viên không mở được file tài liệu", client.get(f"/files/{versions[0][0]}", headers=H("ADMIN")).status_code == 404)

    # 9. nhật ký
    log = client.get("/admin/audit", headers=H("ADMIN"), params={"denied_only": True, "limit": 500}).json()
    acts = {l["action"] for l in log}
    check("Nhật ký ghi các lần bị từ chối (chat_denied, open_file_denied, session_forbidden)", {"chat_denied", "open_file_denied", "session_forbidden"} <= acts, str(sorted(acts)))
    ok = sum(1 for _, o, _ in RESULTS if o)
    print(f"\nKẾT QUẢ: {ok}/{len(RESULTS)} đạt")
    return RESULTS

if __name__ == "__main__":
    res = run(); sys.exit(0 if all(o for _, o, _ in res) else 1)
