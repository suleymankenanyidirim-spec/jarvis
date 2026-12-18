"""JARVIS v2.8 — yapay zeka sağlayıcıları ve API anahtarları.

Anahtarlar HUD → AYARLAR → YAPAY ZEKA bölümünden girilir ve yalnızca bu
bilgisayarda data/api_keys.json içine yazılır (git'e girmez: .gitignore → data/).
Açılışta ortam değişkenlerine de yüklenir, böylece AI Konseyi (core/council.py)
ve ses motoru (GEMINI_API_KEY) aynı anahtarları görür.

"Ana beyin" seçimi: ollama (yerel, varsayılan) · anthropic (Claude) · openai (GPT)
· gemini. Bulut sağlayıcı hata verirse JARVIS otomatik yerel Ollama'ya döner.
Hepsi araç (tool) çağırmayı destekler, yani bilgisayar kontrolü aynen çalışır.
"""
import json
import os
import threading
import uuid

import requests

try:
    from core.paths import data_path
except Exception:                                   # tek başına deneme
    from pathlib import Path

    def data_path(*parts):
        return Path("data").joinpath(*parts)

PROVIDERS = ("ollama", "anthropic", "openai", "gemini")
LABEL = {"ollama": "YEREL", "anthropic": "CLAUDE", "openai": "GPT", "gemini": "GEMINI"}
ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}
DEFAULT_MODEL = {
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-5",
    "gemini": "gemini-3.6-flash",
}
MODEL_ENV = {"openai": "OPENAI_MODEL", "gemini": "GEMINI_MODEL"}
_lock = threading.Lock()


# ------------------------------------------------------------ ayar dosyası
def _path():
    return data_path("api_keys.json")


def load():
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def apply_env():
    """Kaydedilmiş anahtar/modelleri ortam değişkenlerine yükler (HUD'dan girilen kazanır)."""
    data = load()
    for prov, env in ENV.items():
        key = (data.get("keys") or {}).get(prov)
        if key:
            os.environ[env] = key
        model = (data.get("models") or {}).get(prov)
        if model and prov in MODEL_ENV:
            os.environ[MODEL_ENV[prov]] = model


def set_key(provider, key):
    if provider not in ENV:
        return False
    key = (key or "").strip()
    with _lock:
        data = load()
        keys = data.setdefault("keys", {})
        if key:
            keys[provider] = key
            os.environ[ENV[provider]] = key
        else:
            keys.pop(provider, None)
            os.environ.pop(ENV[provider], None)
        _save(data)
    return True


def get_key(provider):
    if provider == "gemini":
        return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    return os.getenv(ENV.get(provider, ""), "") if provider in ENV else ""


def has_key(provider):
    return provider == "ollama" or bool(get_key(provider))


def masked(provider):
    if provider == "ollama":
        return "anahtar gerekmez"
    k = get_key(provider)
    if not k:
        return "anahtar yok"
    return (k[:5] + "…" + k[-4:]) if len(k) > 12 else "••••"


def brain_provider():
    p = load().get("brain", "ollama")
    return p if p in PROVIDERS else "ollama"


def set_brain_provider(provider):
    if provider not in PROVIDERS:
        return False
    with _lock:
        data = load()
        data["brain"] = provider
        _save(data)
    return True


def model_for(provider):
    if provider == "anthropic":             # v3.4: Sonnet'i günlük hakla yalnızca core/router.py seçer
        import config
        return getattr(config, "HAIKU_MODEL", DEFAULT_MODEL["anthropic"])
    return os.getenv(MODEL_ENV.get(provider, ""), "") or DEFAULT_MODEL.get(provider, "")


# --------------------------------------------------- mesaj biçimi dönüştürme
# JARVIS içeride Ollama biçimini kullanır:
#   {"role": "assistant", "content": "...", "tool_calls": [{"id", "function": {"name", "arguments": {}}}]}
#   {"role": "tool", "tool_name": "...", "tool_call_id": "...", "content": "..."}

def _ensure_ids(messages):
    """Ollama'dan gelen araç çağrılarına kimlik ver; araç cevaplarını eşleştir."""
    pending = []
    for m in messages:
        if m.get("role") == "assistant":
            for c in m.get("tool_calls") or []:
                if not c.get("id"):
                    c["id"] = "call_" + uuid.uuid4().hex[:16]
                pending.append(c["id"])
        elif m.get("role") == "tool":
            if m.get("tool_call_id"):
                if m["tool_call_id"] in pending:
                    pending.remove(m["tool_call_id"])
            else:
                m["tool_call_id"] = pending.pop(0) if pending else "call_" + uuid.uuid4().hex[:16]


def _to_openai_messages(messages):
    out = []
    for m in messages:
        role = m.get("role")
        if role == "assistant":
            msg = {"role": "assistant", "content": m.get("content") or ""}
            calls = m.get("tool_calls") or []
            if calls:
                msg["tool_calls"] = [{
                    "id": c["id"], "type": "function",
                    "function": {"name": c["function"]["name"],
                                 "arguments": json.dumps(c["function"].get("arguments") or {},
                                                         ensure_ascii=False)}} for c in calls]
            out.append(msg)
        elif role == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"],
                        "content": str(m.get("content", ""))})
        else:
            out.append({"role": role, "content": str(m.get("content", ""))})
    return out


def _from_openai_message(msg):
    calls = []
    for c in msg.get("tool_calls") or []:
        fn = c.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except json.JSONDecodeError:
                args = {}
        calls.append({"id": c.get("id") or "call_" + uuid.uuid4().hex[:16],
                      "function": {"name": fn.get("name", ""), "arguments": args}})
    out = {"role": "assistant", "content": msg.get("content") or ""}
    if calls:
        out["tool_calls"] = calls
    return out


def _to_anthropic(messages, tools):
    system = "\n\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")
    out = []

    def push(role, blocks):
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": list(blocks)})

    for m in messages:
        role = m.get("role")
        if role == "system":
            continue
        if role == "assistant":
            if m.get("_claude"):            # Claude'un kendi cevabı (düşünme blokları dahil) aynen geri gider
                push("assistant", m["_claude"])
                continue
            blocks = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for c in m.get("tool_calls") or []:
                blocks.append({"type": "tool_use", "id": c["id"], "name": c["function"]["name"],
                               "input": c["function"].get("arguments") or {}})
            if blocks:
                push("assistant", blocks)
        elif role == "tool":
            push("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"],
                           "content": str(m.get("content", ""))}])
        else:
            push("user", [{"type": "text", "text": str(m.get("content", ""))}])
    atools = [{"name": t["function"]["name"],
               "description": t["function"].get("description", ""),
               "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
              for t in tools or [] if t.get("function")]
    return system, out, atools


# ----------------------------------------------------------------- sohbet
def chat(provider, messages, tools=None, timeout=120):
    """Bulut sağlayıcıyla tek tur sohbet → Ollama biçiminde asistan mesajı."""
    key = get_key(provider)
    if not key:
        raise RuntimeError(f"{LABEL.get(provider, provider)} anahtarı girilmemiş.")
    _ensure_ids(messages)
    model = model_for(provider)

    if provider == "anthropic":             # v3.4: resmi SDK, bütçe sayacı ve aylık sınır core/claude.py'de
        from core import claude
        return claude.chat(claude.HAIKU, messages, tools)

    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
    elif provider == "gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    else:
        raise RuntimeError(f"Bilinmeyen sağlayıcı: {provider}")
    body = {"model": model, "messages": _to_openai_messages(messages)}
    if tools:
        body["tools"] = tools
    r = requests.post(url, json=body, timeout=timeout,
                      headers={"Authorization": f"Bearer {key}", "content-type": "application/json"})
    r.raise_for_status()
    return _from_openai_message(r.json()["choices"][0]["message"])


def test_key(provider):
    """Anahtarı kısa bir istekle dener → (başarılı mı, mesaj)."""
    try:
        msg = chat(provider, [{"role": "user", "content": "Sadece 'tamam' yaz."}], timeout=30)
        return True, (msg.get("content") or "tamam").strip()[:40]
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        return False, f"HTTP {code}"
    except Exception as exc:
        return False, str(exc)[:60]
