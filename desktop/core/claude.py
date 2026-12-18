"""Claude istemcisi (v3.4): buluta giden TEK yol. Beyin, konsey ve ekran görüşü buradan geçer; böylece her
cevabın maliyeti sayılır ve aylık sınır hepsi için geçerlidir.

Resmi anthropic SDK'sı kullanılır. Anahtar yalnızca ANTHROPIC_API_KEY ortam değişkeninden okunur; loga yazılmaz.
"""
import importlib.util
import os
import re
import threading

from core import spending
from core.memory_keeper import hide_secrets

HAIKU, SONNET = 1, 2
FALLBACK_BETA = "server-side-fallback-2026-07-01"
_BRAIN_LINE = re.compile(r"ŞU AN CEVAP VEREN BEYİN: .*")
_client_lock = threading.Lock()
_client = (None, None)          # (anahtar, istemci)


class ClaudeError(RuntimeError):
    """Mesajı kullanıcıya gösterilebilecek kısa Türkçe nedendir."""


def _cfg(name, default):
    import config
    return getattr(config, name, default)


def model_name(level):
    return _cfg("SONNET_MODEL", "claude-sonnet-5-5") if level == SONNET else _cfg("HAIKU_MODEL", "claude-haiku-5-5")


def label(model):
    """"claude-haiku-5-5" -> "HAIKU"."""
    parts = str(model or "").split("-")
    return parts[1].upper() if len(parts) > 1 and parts[0] == "claude" else str(model or "").upper()


def _installed():
    return importlib.util.find_spec("anthropic") is not None


def unavailable():
    """Claude şu an kullanılamıyorsa kısa Türkçe neden, kullanılabiliyorsa ""."""
    if os.environ.get("JARVIS_NO_CLOUD"):
        return "bulut kapalı (JARVIS_NO_CLOUD)"
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return "Claude anahtarı girilmemiş (ANTHROPIC_API_KEY)"
    if not _installed():
        return "anthropic paketi kurulu değil (py -m pip install -r requirements.txt)"
    return spending.blocked()


def _get_client():
    global _client
    import anthropic
    key = os.environ["ANTHROPIC_API_KEY"].strip()
    with _client_lock:
        if _client[0] != key:
            _client = (key, anthropic.Anthropic(api_key=key, timeout=float(_cfg("CLAUDE_TIMEOUT", 120)),
                                                max_retries=1))
        return _client[1]


def _reason(exc):
    """SDK hatası -> kısa Türkçe neden."""
    import anthropic
    if isinstance(exc, anthropic.APITimeoutError):
        return "Claude zamanında cevap vermedi"
    if isinstance(exc, anthropic.APIConnectionError):
        return "internet bağlantısı yok ya da Claude'a ulaşılamıyor"
    if isinstance(exc, anthropic.AuthenticationError):
        return "Claude anahtarı geçersiz"
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "Claude anahtarının bu modele izni yok"
    if isinstance(exc, anthropic.RateLimitError):
        return "Claude istek sınırına takıldı, biraz sonra tekrar dene"
    if isinstance(exc, anthropic.APIStatusError):
        if "credit balance" in str(exc).lower():
            return "Anthropic hesabında kredi kalmamış"
        if exc.status_code >= 500:
            return "Claude sunucuları şu an yoğun"
        return f"Claude isteği kabul etmedi (HTTP {exc.status_code})"
    return f"Claude hatası ({type(exc).__name__})"


def _request(level, messages, system=None, tools=None, max_tokens=None):
    reason = unavailable()
    if reason:
        raise ClaudeError(reason)
    import anthropic
    sonnet = level == SONNET
    params = {
        "model": model_name(level),
        "max_tokens": int(max_tokens or (_cfg("SONNET_MAX_TOKENS", 8192) if sonnet
                                         else _cfg("HAIKU_MAX_TOKENS", 4096))),
        "messages": messages,
        "output_config": {"effort": _cfg("SONNET_EFFORT", "medium") if sonnet else _cfg("HAIKU_EFFORT", "low")},
    }
    if system:
        params["system"] = system
    if tools:
        params["tools"] = tools
    try:
        if sonnet:          # güvenlik süzgeci yanlışlıkla reddederse sunucu uygun yedek modelle yeniden dener
            response = _get_client().beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **params)
        else:               # Haiku'da sunucu tarafı yedek yok; ret yerel modele düşer
            response = _get_client().messages.create(**params)
    except anthropic.AnthropicError as exc:
        raise ClaudeError(_reason(exc)) from exc
    spending.record(response.model, response.usage)
    if response.stop_reason == "refusal":
        raise ClaudeError("Claude bu isteği yanıtlamayı reddetti")
    return response


def _text(response):
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _system(messages, own_name):
    """İlk sistem mesajı (kişilik + profil) sabittir ve araç listesiyle birlikte önbelleğe alınır;
    saat, hafıza gibi her istekte değişenler önbellek işaretinden sonra gelir."""
    texts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    texts = [t for t in texts if t.strip()]
    if not texts:
        return None
    blocks = [{"type": "text", "text": texts[0], "cache_control": {"type": "ephemeral"}}]
    rest = hide_secrets("\n\n".join(texts[1:]))
    if rest:
        rest = _BRAIN_LINE.sub(lambda _: f"ŞU AN CEVAP VEREN BEYİN: {own_name}", rest)
        blocks.append({"type": "text", "text": rest})
    return blocks


def chat(level, messages, tools=None):
    """JARVIS'in iç biçimindeki konuşmayı Claude'a sorar; iç biçimde asistan mesajı döndürür."""
    from core import providers
    providers._ensure_ids(messages)
    _, turns, specs = providers._to_anthropic(messages, tools)
    name = model_name(level)
    response = _request(level, turns, _system(messages, f"{label(name)} ({name})"), specs)
    text = _text(response)
    # max_tokens'ta kesilen araç çağrısının parametreleri eksik olabilir: yalnızca tool_use ile bitenler çalışır
    calls = [{"id": b.id, "function": {"name": b.name, "arguments": b.input or {}}}
             for b in response.content if b.type == "tool_use"] if response.stop_reason == "tool_use" else []
    if not text and not calls:
        raise ClaudeError("Claude boş cevap verdi")
    if response.stop_reason == "max_tokens":
        text += "\n\n(Cevap uzunluk sınırında kesildi.)"
    out = {"role": "assistant", "content": text, "model": label(response.model)}
    if calls:
        out["tool_calls"] = calls
        out["_claude"] = response.content       # düşünme blokları araç döngüsünde değiştirilmeden geri gitmeli
    return out


def ask_text(prompt, level=HAIKU, image_b64=None, max_tokens=None):
    """Araçsız tek soru (konsey) ya da görüntülü soru (ekran görüşü)."""
    content = [{"type": "text", "text": prompt}]
    if image_b64:
        content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                       "data": image_b64}})
    text = _text(_request(level, [{"role": "user", "content": content}], max_tokens=max_tokens))
    if not text:
        raise ClaudeError("Claude boş cevap verdi")
    return text
