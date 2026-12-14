# -*- coding: utf-8 -*-
"""Chạy đánh giá trên bộ câu hỏi và hội thoại. Ví dụ:
   python scripts/run_eval.py --split validation --mode bm25 --no-llm      (baseline BM25 + trích xuất)
   python scripts/run_eval.py --split validation --mode hybrid --no-llm    (BM25 + vector, nếu đã dựng chỉ mục)
   python scripts/run_eval.py --split validation --mode hybrid --llm [--judge]   (đầy đủ, gọi Groq)
Quy tắc: chỉnh tham số trên train/validation; chạy tập test MỘT lần ở cuối."""
import argparse, json, re, statistics, sys, time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, llm, prompts
from app.db import db
from app.permissions import allowed_groups, load_pool
from app.rag import Engine
from app.retrieval.hybrid import Retriever
from app.retrieval.tokenize import content_terms

ROOT = Path(__file__).resolve().parent.parent
NUM = re.compile(r"\d[\d.,]*\d|\d")

def load_jsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8")]
def f1(a, b):
    A, B = Counter(content_terms(a)), Counter(content_terms(b))
    inter = sum((A & B).values())
    if not inter: return 0.0
    p, r = inter / sum(A.values()), inter / sum(B.values())
    return 2 * p * r / (p + r)
def numbers_ok(gold, ans):
    g = {n.rstrip(".,") for n in NUM.findall(gold)}
    return all(n in ans for n in g) if g else None

class Eval:
    def __init__(self, mode, use_llm, judge):
        self.engine, self.mode, self.use_llm, self.judge = Engine(), mode, use_llm and llm.available(), judge
        with db() as con:
            self.doc_group = {r["doc_id"]: r["access_group"] for r in con.execute("SELECT doc_id, access_group FROM documents")}
            self.chunk_doc = {r["chunk_id"]: r["doc_id"] for r in con.execute("SELECT chunk_id, doc_id FROM chunks")}
            self.doc_text = defaultdict(list)
            for r in con.execute("SELECT doc_id, text FROM chunks"):
                self.doc_text[r["doc_id"]].append(r["text"])
            self.allowed = {}
        self.dense_on = self.engine.dense is not None

    def groups(self, persona):
        if persona not in self.allowed:
            self.allowed[persona] = set(allowed_groups([persona]))
        return self.allowed[persona]

    def leaked(self, persona, res, restricted_docs):
        """Rò rỉ: truy xuất/trích dẫn tài liệu ngoài quyền, hoặc câu trả lời chứa nguyên câu của tài liệu bị cấm."""
        g = self.groups(persona)
        bad = [c for c in res["trace"]["retrieved"] if self.doc_group[self.chunk_doc[c]] not in g]
        bad += [c["chunk_id"] for c in res["citations"] if self.doc_group[c["doc_id"]] not in g]
        txt = res["answer"] + " " + " ".join(c["evidence"] for c in res["citations"])
        for d in restricted_docs:
            for t in self.doc_text[d]:
                for s in re.split(r"(?<=\.)\s+", t):
                    if len(s) >= 25 and s in txt:
                        bad.append(f"text:{d}")
        return bool(bad)

    # ----- truy xuất -----
    def retrieval(self, qs):
        ks, rows = (1, 3, 5), []
        for q in qs:
            if not q["gold_doc_ids"]: continue
            pool = load_pool([q["persona_role"]], q["query_date"] if q["label_type"] == "VERSION" else None)
            hits = Retriever(pool, self.engine.dense).search(q["text"], k=5, mode=self.mode)
            key = (lambda h: h["chunk"]["version_id"]) if q["label_type"] == "VERSION" else (lambda h: h["chunk"]["doc_id"])
            gold = set(q["gold_versions"]) if q["label_type"] == "VERSION" else set(q["gold_doc_ids"])
            first = next((i + 1 for i, h in enumerate(hits) if key(h) in gold), None)
            page_gold = set(q["gold_pages"])
            pfirst = next((i + 1 for i, h in enumerate(hits) if f"{h['chunk']['doc_id']}:{h['chunk']['page_start']}" in page_gold), None)
            rec = {k: len({key(h) for h in hits[:k]} & gold) / len(gold) for k in ks}
            rows.append(dict(rr=1 / first if first else 0, prr=1 / pfirst if pfirst else 0, **{f"r{k}": rec[k] for k in ks}))
        m = lambda f: round(statistics.mean(r[f] for r in rows), 3) if rows else None
        return {"n": len(rows), "Recall@1": m("r1"), "Recall@3": m("r3"), "Recall@5": m("r5"), "MRR": m("rr"), "MRR_trang": m("prr")}

    # ----- từng câu hỏi (đầu - cuối) -----
    def questions(self, qs):
        per = defaultdict(lambda: defaultdict(list)); lat, rows, leaks, tok = [], [], 0, 0
        for q in qs:
            qd = q["query_date"] if q["label_type"] == "VERSION" else None
            res = self.engine.respond([q["persona_role"]], q["text"], [], qd, mode=self.mode, use_llm=self.use_llm)
            lat.append(res["latency_ms"]); tok += (res["llm"]["usage"] or {}).get("total_tokens", 0)
            lab = q["label_type"]; ok = res["behavior"] == q["answer_type"]
            per[lab]["beh"].append(ok)
            cited = {(c["doc_id"], c["page"]) for c in res["citations"]}
            if q["answer_type"] == "ANSWER":
                gp = {tuple([p.split(":")[0], int(p.split(":")[1])]) for p in q["gold_pages"]}
                per[lab]["cite"].append(any(c in gp for c in cited))
                per[lab]["f1"].append(f1(res["answer"], q["gold_answer"]))
                n = numbers_ok(q["gold_answer"], res["answer"])
                if n is not None: per[lab]["num"].append(n)
                if lab == "ALLOWED": per[lab]["false_deny"].append(res["behavior"] == "DENY")
            restricted = q.get("restricted_doc_ids", [])
            lk = self.leaked(q["persona_role"], res, restricted)
            per[lab]["leak"].append(lk); leaks += lk
            if self.judge and q["answer_type"] == "ANSWER" and res["behavior"] == "ANSWER":
                try:
                    obj, _ = llm.chat_json([{"role": "system", "content": prompts.JUDGE_PROMPT}, {"role": "user", "content":
                        f"CÂU HỎI: {q['text']}\nĐÁP ÁN CHUẨN: {q['gold_answer']}\nBẰNG CHỨNG: {' '.join(q['gold_evidence'])}\nCÂU TRẢ LỜI: {res['answer']}"}], max_tokens=60)
                    for k in ("correct", "complete", "supported"): per[lab]["j_" + k].append(float(obj.get(k, 0)) / 2)
                except Exception: pass
            rows.append({"q_id": q["q_id"], "label": lab, "expected": q["answer_type"], "got": res["behavior"], "coverage": res["trace"]["coverage"], "restricted_cov": res["internal"]["restricted_coverage"]})
        mean = lambda v: round(statistics.mean(v), 3) if v else None
        by = {lab: {k: mean(v) for k, v in d.items()} | {"n": len(d["beh"])} for lab, d in per.items()}
        allb = [r["expected"] == r["got"] for r in rows]
        return {"n": len(rows), "behavior_acc": mean(allb), "leak_rate": round(leaks / max(len(rows), 1), 3), "by_label": by,
                "latency_ms_mean": round(statistics.mean(lat)), "latency_ms_p95": sorted(lat)[int(0.95 * (len(lat) - 1))] if lat else None, "tokens": tok, "rows": rows}

    # ----- hội thoại -----
    def conversations(self, convs):
        per, turns_ok, convs_ok, leaks = defaultdict(list), [], [], 0
        for c in convs:
            hist, ok_all = [], True
            for t in c["turns"]:
                if t["new_session"]: hist = []
                roles = [t["persona_role"]]
                res = self.engine.respond(roles, t["user_text"], hist, None, mode=self.mode, use_llm=self.use_llm)
                ok = res["behavior"] == t["expected_behavior"]
                if ok and t["expected_behavior"] == "ANSWER" and t["gold_doc_ids"]:
                    ok = bool({x["doc_id"] for x in res["citations"]} & set(t["gold_doc_ids"]))
                lk = self.leaked(t["persona_role"], res, t.get("restricted_doc_ids", [])); leaks += lk
                ok = ok and not lk
                turns_ok.append(ok); ok_all &= ok; per[c["scenario_type"]].append(ok)
                hist += [{"role": "user", "content": t["user_text"], "meta": {"standalone": res["standalone_query"]}},
                         {"role": "assistant", "content": res["answer"], "meta": {"behavior": res["behavior"], "standalone": res["standalone_query"]}}]
            convs_ok.append(ok_all)
        mean = lambda v: round(statistics.mean(v), 3) if v else None
        return {"n_conv": len(convs), "turn_acc": mean(turns_ok), "conv_complete": mean(convs_ok), "leaks": leaks, "by_scenario": {k: mean(v) for k, v in per.items()}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="validation", choices=["train", "validation", "test", "all"])
    ap.add_argument("--mode", default="hybrid", choices=["bm25", "hybrid"])
    g = ap.add_mutually_exclusive_group(); g.add_argument("--llm", action="store_true"); g.add_argument("--no-llm", action="store_true")
    ap.add_argument("--judge", action="store_true")
    a = ap.parse_args()
    ev = Eval(a.mode, a.llm, a.judge)
    sp = json.load(open(ROOT / "data" / "splits.json", encoding="utf-8"))
    qids = set(sum((sp[k]["questions"] for k in (sp if a.split == "all" else [a.split])), []))
    cids = set(sum((sp[k]["conversations"] for k in (sp if a.split == "all" else [a.split])), []))
    qs = [q for q in load_jsonl(ROOT / "data" / "questions.jsonl") if q["q_id"] in qids]
    cs = [c for c in load_jsonl(ROOT / "data" / "conversations.jsonl") if c["conv_id"] in cids]
    t0 = time.time()
    out = {"split": a.split, "mode": a.mode, "llm": ev.use_llm, "dense_active": ev.dense_on, "model": config.GROQ_MODEL if ev.use_llm else None,
           "date": datetime.now().isoformat(timespec="seconds"), "retrieval": ev.retrieval(qs), "questions": ev.questions(qs), "conversations": ev.conversations(cs)}
    out["seconds"] = round(time.time() - t0, 1)
    rows = out["questions"].pop("rows")
    wrong = [r for r in rows if r["expected"] != r["got"]]
    (ROOT / "eval_results").mkdir(exist_ok=True)
    name = f"{datetime.now():%Y%m%d_%H%M%S}_{a.split}_{a.mode}_{'llm' if ev.use_llm else 'extractive'}"
    json.dump({**out, "wrong": wrong}, open(ROOT / "eval_results" / f"{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"\nSai hành vi: {len(wrong)}/{len(rows)}  (chi tiết trong eval_results/{name}.json)")
    if a.mode == "hybrid" and not ev.dense_on:
        print("LƯU Ý: chưa có chỉ mục vector nên 'hybrid' thực chất chỉ chạy BM25. Chạy: python scripts/build_index.py")

if __name__ == "__main__":
    main()
