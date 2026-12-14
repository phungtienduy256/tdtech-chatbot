"""Kiểm thử đường gọi Groq bằng máy chủ giả lập (không cần mạng, không tốn khóa API)."""
import json, os, re, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, llm
from app.rag import Engine

STATE = {"mode": "ok", "calls": 0, "seen_prompts": []}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        STATE["calls"] += 1
        assert self.headers["Authorization"] == "Bearer test-key"
        sysmsg, user = body["messages"][0]["content"], body["messages"][-1]["content"]
        STATE["seen_prompts"].append(user)
        if STATE["mode"] == "rate" and STATE["calls"] == 1:
            self.send_response(429); self.send_header("retry-after", "0"); self.end_headers(); self.wfile.write(b"{}"); return
        if "viết lại" in sysmsg or "độc lập" in sysmsg and "standalone" in sysmsg:
            out = {"standalone": "Nghỉ ốm đột xuất phải báo lúc nào?"}
        else:
            ids = re.findall(r"^\[([^\]]+)\]", user, flags=re.M)
            if STATE["mode"] == "badcite": out = {"behavior": "ANSWER", "answer": "Bịa.", "citations": ["D99-v9-p9"]}
            elif STATE["mode"] == "clarify": out = {"behavior": "CLARIFY", "answer": "", "citations": [], "clarify_question": "Bạn hỏi loại nghỉ nào?"}
            elif STATE["mode"] == "noev": out = {"behavior": "NO_EVIDENCE", "answer": "Không đủ căn cứ.", "citations": []}
            else: out = {"behavior": "ANSWER", "answer": "Cần gửi đơn trước ít nhất 3 ngày làm việc.", "citations": ids[:1]}
        data = json.dumps({"model": "mock-model", "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                           "choices": [{"message": {"content": json.dumps(out, ensure_ascii=False)}}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(data)

_SAVED = {}

def teardown_module(_):
    for k, v in _SAVED.items():
        setattr(config, k, v)

def setup_module(_):
    for k in ("GROQ_BASE_URL", "GROQ_API_KEY", "USE_LLM", "LLM_MAX_RETRIES"):
        _SAVED[k] = getattr(config, k)
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    config.GROQ_BASE_URL = f"http://127.0.0.1:{srv.server_port}"
    config.GROQ_API_KEY, config.USE_LLM, config.LLM_MAX_RETRIES = "test-key", True, 2
    globals()["engine"] = Engine()

def ask(q, hist=None):
    return engine.respond(["NV"], q, hist or [], use_llm=True)

def test_tra_loi_co_trich_dan_hop_le():
    STATE.update(mode="ok", calls=0)
    r = ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    assert r["behavior"] == "ANSWER" and r["llm"]["used"] and r["llm"]["model"] == "mock-model"
    assert r["citations"] and r["citations"][0]["page"] >= 1 and r["citations"][0]["evidence"]

def test_prompt_chi_chua_doan_duoc_phep():
    STATE.update(mode="ok"); STATE["seen_prompts"].clear()
    ask("Chênh lệch số liệu bao nhiêu thì phải giải trình bằng văn bản?")     # câu hỏi về tài liệu D35 (NV không được xem)
    ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    joined = " ".join(STATE["seen_prompts"])
    assert "D35" not in joined and "D29" not in joined and "D40" not in joined

def test_thu_lai_khi_429():
    STATE.update(mode="rate", calls=0)
    r = ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    assert r["behavior"] == "ANSWER" and STATE["calls"] >= 2

def test_trich_dan_khong_hop_le_bi_ha_xuong():
    STATE.update(mode="badcite")
    r = ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    assert r["behavior"] == "ANSWER" and all(c["doc_id"] != "D99" for c in r["citations"]) and r["citations"]
    assert "thiếu trích dẫn" in (r["llm"]["error"] or "")

def test_llm_clarify_va_no_evidence():
    STATE.update(mode="clarify")
    assert ask("Cho mình hỏi thủ tục xin nghỉ.")["behavior"] == "CLARIFY"
    STATE.update(mode="noev")
    r = ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    assert r["behavior"] == "NO_EVIDENCE" and r["contact"]

def test_viet_lai_cau_hoi_noi_tiep():
    STATE.update(mode="ok")
    hist = [{"role": "user", "content": "Xin nghỉ phép năm phải gửi đơn trước mấy ngày?", "meta": {"standalone": "Xin nghỉ phép năm phải gửi đơn trước mấy ngày?"}},
            {"role": "assistant", "content": "3 ngày", "meta": {"behavior": "ANSWER"}}]
    r = ask("Thế còn nghỉ ốm đột xuất thì sao?", hist)
    assert r["rewrite"] == "llm_viet_lai" and "ốm" in r["standalone_query"]

def test_loi_mang_chuyen_sang_trich_xuat():
    config.GROQ_BASE_URL = "http://127.0.0.1:9"
    r = ask("Xin nghỉ phép năm phải gửi đơn trước mấy ngày?")
    assert r["behavior"] == "ANSWER" and not r["llm"]["used"] and r["llm"]["error"]
