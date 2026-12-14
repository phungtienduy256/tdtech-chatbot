# -*- coding: utf-8 -*-
"""Giao diện web (Streamlit). Chạy: streamlit run ui/streamlit_app.py
Giao diện chỉ gọi API; mọi kiểm tra quyền đều do backend thực hiện."""
import html, os
from datetime import date
from pathlib import Path
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
API = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
DEMO_ON = os.getenv("SHOW_DEMO_ACCOUNTS", "true").lower() in ("1", "true", "yes")
DEMO_PW = os.getenv("DEMO_PASSWORD", "TDTech@2026")

st.set_page_config(page_title="TD Tech – Trợ lý tài liệu nội bộ", page_icon="💬", layout="wide")

ROLE_VN = {"NV": "Nhân viên", "NS": "Nhân sự", "CNTT": "CNTT", "KT": "Kế toán", "KD": "Kinh doanh", "PL": "Pháp chế",
           "QL": "Quản lý", "BGD": "Ban giám đốc", "ADMIN": "Quản trị"}
GROUP_VN = {"ALL": "Tài liệu chung", "QL": "Dành cho quản lý", "NS_ONLY": "Nhân sự", "CNTT_ONLY": "CNTT", "KT_ONLY": "Kế toán",
            "KD_ONLY": "Kinh doanh", "PL_ONLY": "Pháp chế", "BGD_ONLY": "Ban giám đốc"}
BEHAVIOR = {"ANSWER": ("Có căn cứ trong tài liệu", "ok"), "NO_EVIDENCE": ("Chưa đủ căn cứ", "warn"),
            "CLARIFY": ("Cần làm rõ thêm", "info"), "DENY": ("Không có quyền truy cập", "bad")}
STATUS_VN = {"moi": "Mới", "dang_xu_ly": "Đang xử lý", "da_xong": "Đã xong"}
SUGGEST = ["Xin nghỉ phép năm phải gửi đơn trước mấy ngày?", "Giờ làm việc và giờ nghỉ trưa của công ty?",
           "Quên mật khẩu thì đặt lại ở đâu?", "Đi công tác cần làm thủ tục gì?",
           "Phụ cấp công tác trong nước hiện nay là bao nhiêu?", "Cho mình hỏi thủ tục xin nghỉ."]

st.markdown("""
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 1.2rem; max-width: 1100px;}
.hero {background: linear-gradient(120deg,#4F46E5 0%,#7C3AED 55%,#06B6D4 100%); color:#fff; padding: 20px 26px; border-radius: 18px;
       box-shadow: 0 8px 24px rgba(79,70,229,.25); margin-bottom: 18px;}
.hero h1 {margin:0; font-size: 1.7rem; color:#fff;} .hero p {margin:4px 0 0; opacity:.92; font-size:.98rem;}
.badge {display:inline-block; padding:3px 12px; border-radius:999px; font-size:.78rem; font-weight:600; margin:0 6px 6px 0;}
.badge.ok{background:#DCFCE7;color:#166534}.badge.warn{background:#FEF3C7;color:#92400E}
.badge.info{background:#DBEAFE;color:#1E40AF}.badge.bad{background:#FEE2E2;color:#991B1B}
.badge.role{background:#E0E7FF;color:#3730A3}.badge.grp{background:#CFFAFE;color:#155E75}
.src {background:#fff; border:1px solid #E0E7FF; border-left:5px solid #F97316; border-radius:12px; padding:10px 14px; margin:8px 0;}
.src b {color:#312E81;} .src small {color:#6B7280;}
.quote {background:#FFF7ED; border-radius:8px; padding:8px 12px; color:#7C2D12; font-size:.92rem; margin-top:6px;}
.contact {background:#FFFBEB; border:1px dashed #F59E0B; border-radius:12px; padding:10px 14px; margin:8px 0; color:#78350F;}
.usercard {background:linear-gradient(135deg,#EEF2FF,#fff); border:1px solid #C7D2FE; border-radius:14px; padding:12px 14px; margin-bottom:10px;}
.usercard .nm {font-weight:700; color:#312E81; font-size:1.02rem;}
.stButton>button {border-radius:12px; font-weight:600;}
.stButton>button[kind="primary"] {background:linear-gradient(120deg,#4F46E5,#7C3AED); border:none; color:#fff;}
.stButton>button[kind="primary"]:hover {filter:brightness(1.08);}
div[data-testid="stChatMessage"] {background:#fff; border:1px solid #E5E7EB; border-radius:16px; padding:10px 14px;}
.small {color:#6B7280; font-size:.8rem;}
</style>""", unsafe_allow_html=True)

ss = st.session_state
for k, v in {"token": None, "user": None, "session_id": None, "messages": [], "page": "chat", "pending": None}.items():
    ss.setdefault(k, v)

# ---------------- gọi API ----------------
def call(method, path, **kw):
    headers = {"Authorization": f"Bearer {ss.token}"} if ss.token else {}
    try:
        r = requests.request(method, API + path, headers=headers, timeout=90, **kw)
    except requests.RequestException:
        st.error("Không kết nối được máy chủ. Hãy chắc chắn backend đang chạy (uvicorn app.main:app).")
        st.stop()
    if r.status_code == 401 and ss.token:
        logout("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
    return r

def err(r):
    try: return r.json().get("detail", r.text)
    except Exception: return r.text

def logout(msg=None):
    for k in ("token", "user", "session_id", "messages"):
        ss[k] = None if k != "messages" else []
    ss.page = "chat"
    if msg: ss["flash"] = msg
    st.rerun()

@st.cache_data(ttl=300, show_spinner=False)
def fetch_file(token, version_id):
    r = requests.get(f"{API}/files/{version_id}", headers={"Authorization": f"Bearer {token}"}, timeout=60)
    return r.content if r.status_code == 200 else None

@st.cache_data(ttl=300, show_spinner=False)
def fetch_page(token, version_id, page):
    r = requests.get(f"{API}/files/{version_id}/pages/{page}", headers={"Authorization": f"Bearer {token}"}, timeout=30)
    return r.json() if r.status_code == 200 else None

def do_login(username, password):
    try:
        r = requests.post(f"{API}/auth/login", json={"username": username, "password": password}, timeout=30)
    except requests.RequestException:
        st.error("Không kết nối được máy chủ. Hãy chắc chắn backend đang chạy."); return
    if r.status_code != 200:
        st.error(err(r)); return
    d = r.json(); ss.token, ss.user = d["token"], d["user"]
    ss.page = "admin" if "ADMIN" in d["user"]["roles"] else "chat"
    ss.session_id, ss.messages = None, []
    st.rerun()

def badges(items, cls): return "".join(f'<span class="badge {cls}">{html.escape(i)}</span>' for i in items)

# ---------------- trang đăng nhập ----------------
def login_page():
    st.markdown('<div class="hero"><h1>💬 Trợ lý tài liệu nội bộ TD Tech</h1><p>Hỏi đáp quy trình, hướng dẫn, biểu mẫu và quy định – trả lời có dẫn nguồn.</p></div>', unsafe_allow_html=True)
    if ss.pop("flash", None) if "flash" in ss else None: pass
    c1, c2, c3 = st.columns([1, 1.3, 1])
    with c2:
        with st.form("dang_nhap"):
            st.subheader("Đăng nhập")
            u = st.text_input("Tên đăng nhập")
            p = st.text_input("Mật khẩu", type="password")
            if st.form_submit_button("Đăng nhập", type="primary", width="stretch"):
                do_login(u.strip(), p)
        if DEMO_ON:
            st.markdown('<div class="small">Tài khoản thử nghiệm – bấm để đăng nhập nhanh:</div>', unsafe_allow_html=True)
            demo = [("Nhân viên", "nhanvien1"), ("Nhân sự", "nhansu1"), ("Kế toán", "ketoan1"), ("Trưởng phòng", "quanly1"),
                    ("Ban giám đốc", "bgd1"), ("Quản trị", "admin")]
            cols = st.columns(3)
            for i, (label, user) in enumerate(demo):
                if cols[i % 3].button(label, key=f"demo_{user}", width="stretch"):
                    do_login(user, DEMO_PW)

# ---------------- thanh bên ----------------
def sidebar():
    u = ss.user
    with st.sidebar:
        st.markdown(f'<div class="usercard"><div class="nm">👤 {html.escape(u["display_name"])}</div>'
                    f'{badges([ROLE_VN.get(r, r) for r in u["roles"]], "role")}<br>'
                    f'<span class="small">Được xem:</span><br>{badges([GROUP_VN.get(g, g) for g in u["allowed_groups"]], "grp") or "<span class=small>(không có tài liệu)</span>"}</div>',
                    unsafe_allow_html=True)
        is_admin = "ADMIN" in u["roles"]
        pages = ([("💬 Trò chuyện", "chat")] if not is_admin else []) + [("🛎️ Yêu cầu hỗ trợ", "tickets")] + ([("⚙️ Quản trị", "admin")] if is_admin else [])
        labels = [p[0] for p in pages]
        cur = next((i for i, p in enumerate(pages) if p[1] == ss.page), 0)
        choice = st.radio("Chức năng", labels, index=cur, label_visibility="collapsed")
        ss.page = dict(pages)[choice]
        if ss.page == "chat":
            if st.button("➕ Cuộc trò chuyện mới", width="stretch", type="primary"):
                ss.session_id, ss.messages = None, []; st.rerun()
            st.checkbox("Tra theo ngày cụ thể", key="use_date", help="Dùng khi muốn biết quy định tại một thời điểm trong quá khứ")
            if ss.get("use_date"):
                st.date_input("Ngày áp dụng", value=date.today(), key="qdate", format="DD/MM/YYYY")
            r = call("GET", "/sessions")
            if r.status_code == 200 and r.json():
                st.markdown("**Cuộc trò chuyện gần đây**")
                for s in r.json()[:8]:
                    t = (s["title"] or "Cuộc trò chuyện")[:34]
                    if st.button("🗨️ " + t, key="s_" + s["session_id"], width="stretch"):
                        m = call("GET", f"/sessions/{s['session_id']}/messages")
                        if m.status_code == 200:
                            ss.session_id, ss.messages = s["session_id"], m.json(); st.rerun()
        st.divider()
        if st.button("🚪 Đăng xuất", width="stretch"):
            logout()

# ---------------- trang trò chuyện ----------------
def render_assistant(msg, idx):
    meta = msg.get("meta", {})
    beh = meta.get("behavior")
    if beh in BEHAVIOR:
        text, cls = BEHAVIOR[beh]
        st.markdown(f'<span class="badge {cls}">{text}</span>', unsafe_allow_html=True)
    st.write(msg["content"])
    cites = meta.get("citations") or []
    if cites:
        st.markdown("**📚 Nguồn tham khảo**")
        for i, c in enumerate(cites):
            st.markdown(f'<div class="src"><b>{html.escape(c["title"])}</b><br><small>Mã {c["doc_id"]} · phiên bản {c["version"]} · '
                        f'áp dụng từ {c["effective_date"]} · <b>trang {c["page"]}</b> · mục {html.escape(c["section"])}</small>'
                        f'<div class="quote">“{html.escape(c["evidence"])}”</div></div>', unsafe_allow_html=True)
            b1, b2 = st.columns(2)
            data = fetch_file(ss.token, c["version_id"])
            if data:
                b1.download_button("📄 Mở tài liệu gốc", data, file_name=f'{c["doc_id"]}_v{c["version"]}.pdf', mime="application/pdf",
                                   key=f"dl_{idx}_{i}", width="stretch")
            with b2.popover("📖 Xem cả mục trong tài liệu", width="stretch"):
                pg = fetch_page(ss.token, c["version_id"], c["page"])
                if pg:
                    for s in pg["sections"]:
                        st.markdown(f"**{s['section_path']}**"); st.write(s["text"])
                else:
                    st.write("Không tải được nội dung.")
    if beh in ("NO_EVIDENCE", "DENY") and meta.get("contact"):
        st.markdown(f'<div class="contact">📞 <b>Gợi ý liên hệ:</b> {html.escape(meta["contact"])}</div>', unsafe_allow_html=True)
        prev = ss.messages[idx - 1]["content"] if idx > 0 else ""
        if st.button("📨 Gửi yêu cầu tới bộ phận phụ trách", key=f"tk_{idx}"):
            r = call("POST", "/tickets", json={"question": prev, "contact": meta["contact"], "reason": beh})
            st.toast(f"Đã gửi yêu cầu số #{r.json()['ticket_id']}" if r.status_code == 200 else err(r), icon="✅")
    if meta.get("query_date"):
        st.caption(f"Đã tra theo phiên bản có hiệu lực ngày {meta['query_date']}")

def chat_page():
    st.markdown('<div class="hero"><h1>💬 Hỏi đáp tài liệu nội bộ</h1><p>Mình chỉ trả lời dựa trên tài liệu bạn được phép xem, kèm nguồn để bạn tự kiểm tra.</p></div>', unsafe_allow_html=True)
    if not ss.messages:
        st.markdown("**Bạn có thể bắt đầu bằng một câu hỏi gợi ý:**")
        cols = st.columns(2)
        for i, s in enumerate(SUGGEST):
            if cols[i % 2].button("💡 " + s, key=f"sg_{i}", width="stretch"):
                ss.pending = s; st.rerun()
    for i, m in enumerate(ss.messages):
        with st.chat_message(m["role"], avatar="🧑‍💼" if m["role"] == "user" else "🤖"):
            if m["role"] == "user": st.write(m["content"])
            else: render_assistant(m, i)
    prompt = st.chat_input("Nhập câu hỏi của bạn…") or ss.pop("pending", None)
    if prompt:
        ss.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user", avatar="🧑‍💼"): st.write(prompt)
        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner("Đang tìm trong tài liệu…"):
                body = {"message": prompt, "session_id": ss.session_id}
                if ss.get("use_date") and ss.get("qdate"): body["query_date"] = ss.qdate.isoformat()
                r = call("POST", "/chat", json=body)
        if r.status_code == 200:
            d = r.json(); ss.session_id = d["session_id"]
            ss.messages.append({"role": "assistant", "content": d["answer"], "meta": {
                "behavior": d["behavior"], "citations": d["citations"], "contact": d["contact"], "query_date": d.get("query_date") if ss.get("use_date") else None,
                "latency_ms": d["latency_ms"], "llm": d["llm"], "rewrite": d["rewrite"], "standalone": d["standalone_query"]}})
        else:
            ss.messages.append({"role": "assistant", "content": "Xin lỗi, có lỗi xảy ra: " + err(r), "meta": {}})
        st.rerun()
    if ss.messages and ss.messages[-1]["role"] == "assistant":
        m = ss.messages[-1].get("meta", {})
        if m.get("latency_ms") is not None:
            how = f"Soạn bằng AI ({m['llm']['model']})" if m.get("llm", {}).get("used") else "Trích câu trả lời trực tiếp từ tài liệu"
            note = f" · Hiểu câu hỏi là: “{m['standalone']}”" if m.get("rewrite") not in (None, "doc_lap") else ""
            st.caption(f"⏱ {m['latency_ms']} ms · {how}{note}")

# ---------------- yêu cầu hỗ trợ ----------------
def tickets_page():
    st.markdown('<div class="hero"><h1>🛎️ Yêu cầu hỗ trợ</h1><p>Những câu hỏi chưa có đáp án trong tài liệu sẽ được chuyển tới bộ phận phụ trách.</p></div>', unsafe_allow_html=True)
    with st.form("tk_moi", clear_on_submit=True):
        q = st.text_area("Nội dung cần hỗ trợ", max_chars=1000)
        if st.form_submit_button("📨 Gửi yêu cầu", type="primary") and q.strip():
            r = call("POST", "/tickets", json={"question": q.strip(), "reason": "Gửi trực tiếp"})
            st.success(f"Đã gửi yêu cầu số #{r.json()['ticket_id']}") if r.status_code == 200 else st.error(err(r))
    r = call("GET", "/tickets")
    if r.status_code == 200:
        rows = [{"Số": t["ticket_id"], "Nội dung": t["question"], "Bộ phận": t["contact"] or "", "Trạng thái": STATUS_VN.get(t["status"], t["status"]), "Ngày gửi": t["created_at"]} for t in r.json()]
        st.dataframe(rows, width="stretch", hide_index=True) if rows else st.info("Bạn chưa gửi yêu cầu nào.")

# ---------------- quản trị ----------------
def admin_page():
    st.markdown('<div class="hero"><h1>⚙️ Quản trị hệ thống</h1><p>Quản lý tài khoản, nguồn tài liệu và nhật ký truy cập. Quản trị viên không đọc được nội dung tài liệu.</p></div>', unsafe_allow_html=True)
    t1, t2, t3, t4, t5 = st.tabs(["👥 Tài khoản", "📚 Tài liệu", "🧾 Nhật ký truy cập", "🛎️ Yêu cầu hỗ trợ", "📊 Thống kê"])
    all_roles = list(ROLE_VN.keys())
    with t1:
        users = call("GET", "/admin/users").json()
        st.dataframe([{"Mã": u["user_id"], "Tên đăng nhập": u["username"], "Họ tên": u["display_name"], "Vai trò": ", ".join(ROLE_VN.get(r, r) for r in u["roles"]), "Trạng thái": "Hoạt động" if u["status"] == "active" else "Đã khóa"} for u in users], width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1, st.form("tk_new", clear_on_submit=True):
            st.markdown("**Tạo tài khoản mới**")
            un = st.text_input("Tên đăng nhập"); dn = st.text_input("Họ tên"); pw = st.text_input("Mật khẩu (ít nhất 8 ký tự)", type="password")
            ro = st.multiselect("Vai trò", all_roles, default=["NV"], format_func=lambda r: ROLE_VN[r])
            if st.form_submit_button("Tạo tài khoản", type="primary"):
                r = call("POST", "/admin/users", json={"username": un, "password": pw, "display_name": dn, "roles": ro})
                st.success("Đã tạo tài khoản") if r.status_code == 200 else st.error(err(r))
        with c2:
            st.markdown("**Sửa tài khoản**")
            sel = st.selectbox("Chọn tài khoản", users, format_func=lambda u: f'{u["username"]} – {u["display_name"]}')
            new_roles = st.multiselect("Vai trò mới", all_roles, default=sel["roles"], format_func=lambda r: ROLE_VN[r], key=f'r_{sel["user_id"]}')
            if st.button("Cập nhật vai trò", width="stretch"):
                r = call("PUT", f'/admin/users/{sel["user_id"]}/roles', json={"roles": new_roles}); st.success("Đã cập nhật") if r.status_code == 200 else st.error(err(r))
            npw = st.text_input("Mật khẩu mới", type="password", key="npw")
            if st.button("Đặt lại mật khẩu", width="stretch"):
                r = call("PUT", f'/admin/users/{sel["user_id"]}/password', json={"password": npw}); st.success("Đã đặt lại") if r.status_code == 200 else st.error(err(r))
            lock = sel["status"] == "active"
            if st.button("🔒 Khóa tài khoản" if lock else "🔓 Mở khóa tài khoản", width="stretch"):
                r = call("PUT", f'/admin/users/{sel["user_id"]}/status', json={"status": "disabled" if lock else "active"}); st.rerun() if r.status_code == 200 else st.error(err(r))
    with t2:
        docs = call("GET", "/admin/documents").json()
        st.dataframe([{"Mã": d["doc_id"], "Tên tài liệu": d["title"], "Loại": d["doc_type"], "Nhóm xem": GROUP_VN.get(d["access_group"], d["access_group"]), "Phiên bản": d["version"], "Áp dụng từ": d["effective_date"], "Hết hiệu lực": d["expiry_date"] or "", "Hiện hành": "✔" if d["is_current"] else ""} for d in docs], width="stretch", hide_index=True)
        with st.form("up", clear_on_submit=True):
            st.markdown("**Tải lên tài liệu hoặc phiên bản mới** (PDF, DOCX, TXT)")
            f = st.file_uploader("Chọn tệp", type=["pdf", "docx", "txt"])
            ids = [""] + sorted({d["doc_id"] for d in docs})
            c1, c2, c3 = st.columns(3)
            doc_id = c1.selectbox("Phiên bản mới của tài liệu (bỏ trống nếu là tài liệu mới)", ids)
            title = c2.text_input("Tên tài liệu (nếu là tài liệu mới)")
            dtype = c3.selectbox("Loại", ["Quy trình", "Hướng dẫn", "Quy định", "Chính sách", "FAQ", "Biểu mẫu", "Sổ tay", "Tài liệu"])
            c4, c5, c6, c7 = st.columns(4)
            dept = c4.selectbox("Phòng ban", ["NS", "HC", "KT", "CNTT", "KD", "PL", "BGD"])
            grp = c5.selectbox("Nhóm được xem", list(GROUP_VN.keys()), format_func=lambda g: GROUP_VN[g])
            ver = c6.text_input("Phiên bản", "1.0"); eff = c7.date_input("Ngày áp dụng", value=date.today(), format="DD/MM/YYYY")
            if st.form_submit_button("Tải lên và lập chỉ mục", type="primary") and f:
                r = call("POST", "/admin/documents", files={"file": (f.name, f.getvalue())},
                         data={"doc_id": doc_id, "title": title, "doc_type": dtype, "dept_id": dept, "access_group": grp, "version": ver, "effective_date": eff.isoformat()})
                st.success(f"Đã nạp {r.json()['chunks']} đoạn cho {r.json()['version_id']}") if r.status_code == 200 else st.error(err(r))
    with t3:
        only = st.checkbox("Chỉ hiện các lần bị từ chối", value=False)
        logs = call("GET", "/admin/audit", params={"limit": 300, "denied_only": only}).json()
        st.dataframe([{"Thời gian": l["ts"], "Người dùng": l["user_id"], "Hành động": l["action"], "Tài liệu": l["doc_id"] or "", "Kết quả": "Được phép" if l["allowed"] else "Bị từ chối", "Chi tiết": l["detail"] or ""} for l in logs], width="stretch", hide_index=True)
    with t4:
        tks = call("GET", "/admin/tickets").json()
        st.dataframe([{"Số": t["ticket_id"], "Người gửi": t["user_id"], "Nội dung": t["question"], "Bộ phận": t["contact"] or "", "Trạng thái": STATUS_VN.get(t["status"], t["status"]), "Ngày": t["created_at"]} for t in tks], width="stretch", hide_index=True)
        if tks:
            c1, c2, c3 = st.columns([1, 1, 2])
            tid = c1.selectbox("Yêu cầu số", [t["ticket_id"] for t in tks]); stt = c2.selectbox("Trạng thái", list(STATUS_VN), format_func=lambda s: STATUS_VN[s])
            note = c3.text_input("Ghi chú")
            if st.button("Cập nhật yêu cầu"):
                r = call("PUT", f"/admin/tickets/{tid}", json={"status": stt, "note": note}); st.rerun() if r.status_code == 200 else st.error(err(r))
    with t5:
        s = call("GET", "/admin/stats").json()
        c = st.columns(4)
        c[0].metric("Người dùng", s["users"]); c[1].metric("Tài liệu", s["documents"]); c[2].metric("Phiên bản", s["versions"]); c[3].metric("Đoạn văn", s["chunks"])
        c = st.columns(4)
        c[0].metric("Tin nhắn", s["chat_messages"]); c[1].metric("Lần bị từ chối", s["denied_events"]); c[2].metric("Yêu cầu chưa xong", s["tickets_open"]); c[3].metric("Lần gọi Groq", s["llm"]["calls"])
        st.caption(f'AI (Groq): {"bật – " + str(s["engine"]["model"]) if s["engine"]["llm"] else "tắt – đang trích xuất trực tiếp"} · Tìm kiếm vector: {"bật" if s["engine"]["dense"] else "tắt (chỉ BM25)"}')
        if st.button("Xóa bộ nhớ đệm câu trả lời"):
            call("DELETE", "/admin/cache"); st.success("Đã xóa")

# ---------------- điều hướng ----------------
if not ss.token:
    if ss.get("flash"): st.warning(ss.pop("flash"))
    login_page()
else:
    sidebar()
    {"chat": chat_page, "tickets": tickets_page, "admin": admin_page}[ss.page]()
