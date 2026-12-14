# -*- coding: utf-8 -*-
"""Gọi Groq qua giao diện tương thích OpenAI (POST /chat/completions). Có thử lại khi bị giới hạn tốc độ (429)."""
import json, re, time, logging
import requests
from . import config

log = logging.getLogger("tdtech.llm")
STATS = {"calls": 0, "errors": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_latency_ms": 0}

class LLMError(Exception):
    pass

def available() -> bool:
    return bool(config.USE_LLM and config.GROQ_API_KEY)

def _headers():
    return {"Authorization": f"Bearer {config.GROQ_API_KEY}", "Content-Type": "application/json"}

def list_models():
    r = requests.get(f"{config.GROQ_BASE_URL}/models", headers=_headers(), timeout=config.LLM_TIMEOUT)
    r.raise_for_status()
    return [m["id"] for m in r.json().get("data", [])]

def parse_json(text: str) -> dict:
    """Lấy JSON từ câu trả lời của mô hình (kể cả khi bọc trong ```json ... ```)."""
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S)
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, flags=re.S)
        if not m:
            raise LLMError("Mô hình không trả về JSON")
        return json.loads(m.group(0))

def chat(messages, json_mode=True, temperature=0.0, max_tokens=700, model=None) -> dict:
    """Trả {'text', 'usage', 'latency_ms', 'model'}. Ném LLMError nếu thất bại sau khi thử lại."""
    if not config.GROQ_API_KEY:
        raise LLMError("Chưa cấu hình GROQ_API_KEY")
    body = {"model": model or config.GROQ_MODEL, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    last = None
    for attempt in range(config.LLM_MAX_RETRIES + 1):
        t0 = time.time()
        try:
            r = requests.post(f"{config.GROQ_BASE_URL}/chat/completions", headers=_headers(), json=body, timeout=config.LLM_TIMEOUT)
        except requests.RequestException as e:
            last = f"Lỗi mạng: {e}"
            time.sleep(min(2 ** attempt, 8)); continue
        if r.status_code == 200:
            data = r.json()
            usage = data.get("usage", {}) or {}
            ms = int((time.time() - t0) * 1000)
            STATS["calls"] += 1; STATS["total_latency_ms"] += ms
            STATS["prompt_tokens"] += usage.get("prompt_tokens", 0); STATS["completion_tokens"] += usage.get("completion_tokens", 0)
            return {"text": data["choices"][0]["message"]["content"], "usage": usage, "latency_ms": ms, "model": data.get("model", body["model"])}
        if r.status_code == 400 and json_mode and "response_format" in r.text:
            body.pop("response_format", None); json_mode = False; continue    # mô hình không hỗ trợ chế độ JSON
        if r.status_code in (401, 403):
            STATS["errors"] += 1
            raise LLMError("Khóa Groq không hợp lệ hoặc không có quyền (HTTP %d)" % r.status_code)
        if r.status_code in (429, 500, 502, 503, 504):
            wait = float(r.headers.get("retry-after", 0) or 0) or min(2 ** attempt, 20)
            last = f"HTTP {r.status_code}"
            time.sleep(wait); continue
        STATS["errors"] += 1
        raise LLMError(f"HTTP {r.status_code}: {r.text[:200]}")
    STATS["errors"] += 1
    raise LLMError(f"Hết số lần thử ({last})")

def chat_json(messages, **kw) -> tuple[dict, dict]:
    res = chat(messages, json_mode=True, **kw)
    return parse_json(res["text"]), res
