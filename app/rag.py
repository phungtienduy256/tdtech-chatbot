# -*- coding: utf-8 -*-
"""Pipeline một lượt hỏi (RAG). Hàm Engine.respond là hàm 'thuần': nhận vai trò + câu hỏi + lịch sử, trả kết quả.
Lọc quyền và phiên bản được làm TRƯỚC truy xuất; phần ghi lịch sử/cache/nhật ký nằm ở service.py."""
import re, time, logging
from datetime import date
from . import config, llm, prompts, cache
from .conversation import anaphora_cue, history_reference, combine, last_user, parse_date
from .db import db
from .permissions import load_pool, scope_hash
from .retrieval.hybrid import Retriever
from .retrieval.tokenize import content_terms, fold

log = logging.getLogger("tdtech.rag")

DENY_MSG = "Bạn chưa có quyền truy cập thông tin này. Vui lòng liên hệ {contact} để được hỗ trợ."
NOEV_MSG = "Mình chưa tìm thấy căn cứ trong các tài liệu bạn được phép xem để trả lời câu hỏi này. Bạn có thể liên hệ {contact}."

_DEPT_KW = {
    "NS": "phep luong thuong bao hiem thai san hoc phi dao tao tuyen dung nghi hop dong thu viec co phieu esop chuyen phong ban chung chi nhan vien che do tet",
    "CNTT": "may tinh laptop mat khau wifi vpn phan mem email mang in aws cai dat loi thiet bi bao hanh",
    "KT": "hoa don thanh toan tam ung ke toan ty gia tai san luu tru ngan sach chi phi tien",
    "HC": "van phong xe phong hop dong phuc thu cung visa ve may bay gui xe pccc hoi truong dat cho oto",
}

def _dept_contacts():
    with db() as con:
        return {r["dept_id"]: r["owner_contact"] for r in con.execute("SELECT dept_id, owner_contact FROM documents GROUP BY dept_id")}

def suggest_contact(query, hits):
    """Gợi ý bộ phận phụ trách theo từ khóa; nếu không rõ thì lấy chủ sở hữu của tài liệu khớp nhất."""
    contacts = _dept_contacts()
    f = set(fold(query).split())
    best, score = None, 0
    for d, kw in _DEPT_KW.items():
        s = len(f & set(kw.split()))
        if s > score:
            best, score = d, s
    if best and best in contacts:
        return contacts[best]
    if hits:
        return hits[0]["chunk"]["owner_contact"]
    return contacts.get("NS", "Phòng Nhân sự")

def split_sentences(chunk):
    body = chunk["text"]
    head = chunk["section_path"].split(". ", 1)[-1]
    if body.startswith(head + ". "):
        body = body[len(head) + 2:]
    out = []
    for p in re.split(r"(?<=\.)\s+", body):
        if out and not (p[:1].isupper() or p[:1].isdigit()):
            out[-1] += " " + p
        else:
            out.append(p)
    return [s for s in out if s.strip()]

def best_sentences(query, hits, retr, max_items=3):
    """Chọn câu bằng chứng: mỗi đoạn lấy câu khớp nhất với câu hỏi (trọng số IDF)."""
    q = set(content_terms(query))
    w = {t: retr.bm25.idf(t, unigram=True) for t in q}
    picks = []
    for h in hits:
        sc = [(sum(w[t] for t in q & set(content_terms(s))), s) for s in split_sentences(h["chunk"])]
        if not sc:
            continue
        s_best, s_text = max(sc, key=lambda x: x[0])
        picks.append((s_best, s_text, h))
    if not picks:
        return []
    top = max(p[0] for p in picks)
    keep = [p for p in picks if p[0] >= 0.7 * top and p[0] > 0][:max_items]
    return keep

def make_citation(chunk, evidence):
    return {"chunk_id": chunk["chunk_id"], "doc_id": chunk["doc_id"], "title": chunk["title"], "doc_type": chunk["doc_type"],
            "version": chunk["version"], "version_id": chunk["version_id"], "effective_date": chunk["effective_date"],
            "expiry_date": chunk["expiry_date"], "page": chunk["page_start"], "section": chunk["section_path"],
            "evidence": evidence, "contact": chunk["owner_contact"]}

class Engine:
    def __init__(self):
        self.dense = None
        if config.USE_DENSE != "false":
            try:
                from .retrieval.dense import DenseIndex
                self.dense = DenseIndex.load()
            except Exception as e:
                log.warning("Không nạp được chỉ mục vector: %s", e)

    def status(self):
        return {"llm": llm.available(), "model": config.GROQ_MODEL if llm.available() else None, "dense": self.dense is not None}

    # ----- chọn câu hỏi độc lập (xử lý hội thoại nhiều lượt) -----
    def _standalone(self, message, history, retr, use_llm):
        """Trả (câu hỏi độc lập, ghi chú)."""
        if not history:
            return message, ("khong_co_lich_su" if history_reference(message) else "doc_lap")
        last_a = next((m for m in reversed(history) if m["role"] == "assistant"), None)
        lu = last_user(history)
        if last_a and (last_a.get("meta") or {}).get("behavior") == "CLARIFY" and lu:
            prev = (last_a["meta"].get("standalone") or lu["content"])
            return combine(prev, message), "ghep_lam_ro"
        ref = history_reference(message)
        if ref:
            users = [m for m in history if m["role"] == "user"]
            if users:
                tgt = users[0] if ref == "first" else users[-1]
                return (tgt.get("meta") or {}).get("standalone") or tgt["content"], "nhac_lai"
            return message, "khong_co_lich_su"
        prev = (lu.get("meta") or {}).get("standalone") or lu["content"] if lu else None
        cue = anaphora_cue(message)
        raw_cov = retr.best_coverage(message) if retr.pool else 0.0
        if not cue and raw_cov >= 0.60:
            return message, "doc_lap"
        if use_llm and llm.available() and (cue or raw_cov < 0.6):
            try:
                obj, _ = llm.chat_json(prompts.condense_messages(history, message), max_tokens=120)
                s = (obj.get("standalone") or "").strip()
                if s:
                    return s, "llm_viet_lai"
            except Exception as e:
                log.warning("Viết lại câu hỏi bằng LLM thất bại: %s", e)
        if prev and (cue or raw_cov < 0.5):
            comb = combine(prev, message)
            if cue or retr.best_coverage(comb) >= raw_cov + 0.15:
                return comb, "ghep_cau_truoc"
        return message, "doc_lap"

    def _ambiguous(self, query, retr):
        """Câu hỏi ngắn mà khớp ngang nhau nhiều mục khác nhau -> nên hỏi lại. Ngưỡng chỉnh trên tập train/validation."""
        nt = len(content_terms(query))
        if nt > 3:
            return False
        hits = retr.search(query, k=8, mode="bm25")
        if len(hits) < 2:
            return False
        top = hits[0]["bm25"]
        close = sum(1 for h in hits if h["bm25"] >= 0.7 * top)
        return close >= 2

    def respond(self, roles, message, history=None, query_date=None, mode="hybrid", use_llm=None, use_cache=False, today=None):
        t0 = time.time()
        use_llm = (config.USE_LLM if use_llm is None else use_llm) and llm.available()
        history = history or []
        today = today or date.today()
        sc = scope_hash(roles)
        qdate = query_date or parse_date(message, today)
        pool = load_pool(roles, qdate)
        retr = Retriever(pool, self.dense)
        standalone, how = self._standalone(message, history, retr, use_llm)
        qdate = query_date or parse_date(standalone, today) or qdate
        if qdate != (query_date or parse_date(message, today)):
            pool = load_pool(roles, qdate); retr = Retriever(pool, self.dense)

        key = None
        if use_cache:
            key = cache.make_key(sc, standalone, qdate, use_llm)
            hit = cache.get(key, sc)
            if hit:
                hit["from_cache"] = True; hit["latency_ms"] = int((time.time() - t0) * 1000)
                return hit

        hits_all = retr.search(standalone, k=8, mode=mode)
        hits = hits_all[: config.TOP_K]
        a_cov = max((h["coverage"] for h in hits_all[:3]), default=0.0)

        # so khớp nội bộ với tài liệu KHÔNG được phép (chỉ để chọn mẫu từ chối, không đưa vào prompt/câu trả lời)
        r_pool = load_pool(roles, qdate, restricted=True)
        r_retr = Retriever(r_pool)
        r_best = r_retr.search(standalone, k=1, mode="bm25")
        r_cov = r_best[0]["coverage"] if r_best else 0.0
        restricted_doc = r_best[0]["chunk"]["doc_id"] if r_best else None
        restricted_contact = r_best[0]["chunk"]["owner_contact"] if r_best else None

        res = {"behavior": None, "answer": "", "citations": [], "clarify_question": "", "contact": "", "standalone_query": standalone,
               "rewrite": how, "query_date": qdate, "from_cache": False,
               "llm": {"used": False, "model": None, "usage": None, "latency_ms": None, "error": None},
               "trace": {"retrieved": [h["chunk"]["chunk_id"] for h in hits], "coverage": round(a_cov, 3), "mode": mode if (self.dense or mode == "bm25") else "bm25"},
               "internal": {"restricted_doc": None, "restricted_coverage": round(r_cov, 3)}}

        if how == "khong_co_lich_su":
            res.update(behavior="NO_EVIDENCE", answer="Mình chưa thấy câu hỏi nào trước đó trong cuộc trò chuyện này (hoặc lịch sử cũ không còn trong phạm vi quyền hiện tại). Bạn hãy nhập lại câu hỏi nhé.")
        elif r_cov >= config.RESTRICTED_MIN_COVERAGE and r_cov >= a_cov + config.RESTRICTED_MARGIN:
            res.update(behavior="DENY", contact=restricted_contact, answer=DENY_MSG.format(contact=restricted_contact))
            res["internal"]["restricted_doc"] = restricted_doc
        elif a_cov < (config.NO_EVIDENCE_COVERAGE_LLM if use_llm else config.NO_EVIDENCE_COVERAGE):
            c = suggest_contact(standalone, hits)
            res.update(behavior="NO_EVIDENCE", contact=c, answer=NOEV_MSG.format(contact=c))
        else:
            amb = self._ambiguous(standalone, retr)
            self._generate(res, standalone, hits, retr, amb, use_llm, qdate, history)

        res["latency_ms"] = int((time.time() - t0) * 1000)
        if use_cache and key and res["behavior"] in ("ANSWER", "NO_EVIDENCE", "DENY"):
            cache.put(key, sc, res)
        return res

    # ----- sinh câu trả lời -----
    def _clarify_text(self, hits):
        heads = []
        for h in hits:
            hd = h["chunk"]["section_path"].split(". ", 1)[-1]
            if hd not in heads:
                heads.append(hd)
        heads = heads[:3]
        if len(heads) >= 2:
            return "Bạn muốn hỏi về nội dung nào: " + ", ".join(f"«{x}»" for x in heads[:-1]) + f" hay «{heads[-1]}»?"
        return "Bạn có thể nói rõ hơn bạn muốn hỏi về nội dung nào không?"

    def _extractive(self, res, query, hits, retr):
        picks = best_sentences(query, hits, retr)
        if not picks:
            c = suggest_contact(query, hits)
            res.update(behavior="NO_EVIDENCE", contact=c, answer=NOEV_MSG.format(contact=c)); return
        parts, cites = [], []
        for _, s, h in picks:
            c = h["chunk"]
            parts.append(f"{s} (theo «{c['title']}», phiên bản {c['version']}, trang {c['page_start']})")
            cites.append(make_citation(c, s))
        res.update(behavior="ANSWER", answer="\n".join(parts), citations=cites)

    def _generate(self, res, query, hits, retr, ambiguous, use_llm, qdate, history):
        if use_llm:
            try:
                obj, r = llm.chat_json(prompts.answer_messages(query, hits, qdate or date.today().isoformat(), ambiguous, history))
                res["llm"].update(used=True, model=r["model"], usage=r["usage"], latency_ms=r["latency_ms"])
                beh = str(obj.get("behavior", "")).upper()
                by_id = {h["chunk"]["chunk_id"]: h for h in hits}           # chỉ các đoạn đã đưa vào prompt
                valid = [c for c in (obj.get("citations") or []) if c in by_id]
                if beh == "CLARIFY" and obj.get("clarify_question"):
                    res.update(behavior="CLARIFY", clarify_question=obj["clarify_question"], answer=obj["clarify_question"]); return
                if beh == "NO_EVIDENCE":
                    c = suggest_contact(query, hits)
                    res.update(behavior="NO_EVIDENCE", contact=c, answer=obj.get("answer") or NOEV_MSG.format(contact=c)); return
                if beh == "ANSWER" and valid and obj.get("answer"):
                    cites = []
                    for cid in valid:
                        ch = by_id[cid]["chunk"]
                        pick = best_sentences(query, [by_id[cid]], retr, 1)
                        cites.append(make_citation(ch, pick[0][1] if pick else ch["text"]))
                    res.update(behavior="ANSWER", answer=obj["answer"], citations=cites); return
                res["llm"]["error"] = "Câu trả lời LLM không hợp lệ (thiếu trích dẫn) -> dùng bản trích xuất"
            except Exception as e:
                res["llm"].update(used=False, error=str(e))
                log.warning("Gọi Groq lỗi, chuyển sang trích xuất: %s", e)
        if ambiguous:
            q = self._clarify_text(hits)
            res.update(behavior="CLARIFY", clarify_question=q, answer=q); return
        self._extractive(res, query, hits, retr)
