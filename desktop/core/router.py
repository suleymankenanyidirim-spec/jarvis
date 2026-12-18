"""Akıllı model seçimi (v3.4). Ayrı bir sınıflandırma modeli çağrılmaz; kararı kurallar verir.

  0 YEREL   qwen3:8b — varsayılan: sohbet, kısa sorular, araç komutları
  1 HAIKU   uzun metin, kod, analiz, karşılaştırma; "Haiku'ya sor", "daha akıllı düşün"; yerel model emin değilse
  2 SONNET  "derin düşün", "Sonnet'e sor" ve planlı görevler (günde en fazla SONNET_DAILY_LIMIT)

Claude kullanılamıyorsa (anahtar/internet yok, bütçe doldu, ret) yerel model cevaplar. Kullanıcı Claude'u adıyla
istediyse nedeni cevabın başında söylenir.
"""
import re

from core import claude, spending, tool_registry
from core.claude import HAIKU, SONNET
from core.turkish import fold

LOCAL = 0
UNCERTAIN_HINT = ("Bir bilgi sorusunun cevabını bilmiyorsan ya da doğruluğundan emin değilsen tahmin etme: yalnızca "
                  "[EMİN DEĞİLİM] yaz, başka hiçbir şey ekleme. Selamlaşma, sohbet, görüş ve komutlarda bunu yazma.")
_MARKERS = ("emindeğilim", "emindegilim")

# Kalıplar turkish.fold çıktısına göre yazılır (küçük harf, ı -> i).
_ASK = r"(?:sor|daniş|danis|düşün|dusun|cevap|yanit|anlat|açikla|yaz|incele|analiz)"
_SONNET_RE = re.compile(rf"\bderin(?:ce|lemesine|den)?\s+(?:bir\s+)?(?:düşün|dusun|analiz)|\bsonnet\W?(?:e|ile|le)\b.*{_ASK}")
_HAIKU_RE = re.compile(rf"\bhaiku\W?(?:ya|yla|ile)\b.*{_ASK}|\bdaha\s+(?:akilli|zeki|iyi|dikkatli)\s+(?:düşün|dusun)")
_HARD_RE = re.compile(
    r"```|traceback|\bpython|javascript|typescript|\bc\+\+|\bhtml\b|\bsql\b|\bgdscript|\bdebug|hata ayikla"
    r"|\bkod(?:u|unu|lar|lari|larini|la|lama|lamayi|da|daki)?\b|\bscript|\balgoritma|\bfonksiyon"
    r"|\banaliz|\bkarşilaştir|\bkiyasla|arasindaki fark|\bartilari|dezavantaj|\bispatla|\bstrateji")
_COMMAND_RE = re.compile(r"\b(?:aç|kapat|başlat|durdur|oynat|çal|hatirlat|kilitle|kopyala|yapiştir|göster|duraklat)"
                         r"(?:ir misin|ar misin|sana|in)?\W*$")


class Route:
    """Tek bir sorunun model seçimi. `allowed`: kaynağın (telefon) araç kısıtı; None = hepsi."""

    def __init__(self, level=LOCAL, explicit=False, allowed=None, sonnet_key=None, hint=False):
        self.level = level
        self.explicit = explicit
        self.allowed = allowed
        self.sonnet_key = sonnet_key
        self.hint = hint                # yerel modele "emin değilsen işaretle" denecek mi
        self.note = ""                  # cevabın başında söylenecek açıklama
        self.failure = ""
        self.answered = False

    def prefix(self):
        return self.note + " " if self.note else ""

    def fail(self, reason):
        """Claude cevap veremedi: bu soru yerel modelle sürer."""
        self.failure = str(reason)
        if self.explicit:
            name = "Sonnet'e" if self.level == SONNET else "Haiku'ya"
            self.note = f"{name} soramadım: {self.failure}. Yerel modelle cevaplıyorum."
        if self.sonnet_key and not self.answered:
            try:
                spending.release_sonnet(self.sonnet_key)
            except spending.BrokenLedger:
                pass
        self.sonnet_key = None
        self.level = LOCAL
        self.hint = False


def _cfg(name, default):
    import config
    return getattr(config, name, default)


def wanted_level(text):
    """(seviye, kullanıcı adıyla mı istedi) — yalnızca metne bakar."""
    low = fold(text)
    if _SONNET_RE.search(low):
        return SONNET, True
    if _HAIKU_RE.search(low):
        return HAIKU, True
    if len(low) < 120 and (_COMMAND_RE.search(low) or tool_registry.specific_intent(text)):
        return LOCAL, False
    if len(low) > int(_cfg("ROUTER_LONG_TEXT", 400)) or _HARD_RE.search(low):
        return HAIKU, False
    return LOCAL, False


def open_route(text, allowed=None, local_brain=True):
    """Soru için yol açar. local_brain: ana beyin yerel mi (GPT/Gemini/Claude elle seçildiyse False)."""
    if not _cfg("ROUTER_ENABLED", True):
        return Route(allowed=allowed)
    level, explicit = wanted_level(text)
    if not local_brain and not explicit:
        return Route(allowed=allowed)           # elle seçilmiş beyin kendi kuralıyla cevaplar
    reason = claude.unavailable()
    if level == LOCAL:
        return Route(allowed=allowed, hint=not reason and bool(_cfg("ROUTER_ESCALATE", True)))
    route = Route(level, explicit, allowed)
    if reason:
        route.fail(reason)
    elif level == SONNET:
        _take_sonnet(route)
    return route


def planned_route(task_id=None):
    """Planlı görev: planı ve sonucu Sonnet yazar; günlük hak bittiyse Haiku."""
    if not _cfg("ROUTER_ENABLED", True) or claude.unavailable():
        return Route()
    route = Route(SONNET, allowed=frozenset())
    _take_sonnet(route, f"gorev-{task_id}" if task_id else None)
    return route


def _take_sonnet(route, key=None):
    try:
        route.sonnet_key = spending.reserve_sonnet(key)
    except spending.BrokenLedger as exc:
        route.fail(exc)
        return
    if not route.sonnet_key:
        route.level = HAIKU
        if route.explicit:
            route.note = f"Bugünkü {int(_cfg('SONNET_DAILY_LIMIT', 3))} Sonnet hakkı doldu, Haiku cevaplıyor."


def _letters(text):
    return re.sub(r"[^a-zçğöşü]", "", fold(text))


def is_uncertain(text):
    """Yerel modelin cevabı "emin değilim" işaretiyle mi başlıyor?"""
    return _letters(text).startswith(_MARKERS)


def may_be_uncertain(text):
    """Akışta gelen ilk parça işaretin başlangıcı olabilir mi? (Öyleyse ekrana yazmadan beklenir.)"""
    head = _letters(text)
    return any(m.startswith(head) for m in _MARKERS)
