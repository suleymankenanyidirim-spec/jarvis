"""Bulut bütçe sigortası (v3.4): her Claude cevabının maliyeti data/harcama.json'a yazılır.

Fiyatlar ve kur config.py'de (CLAUDE_PRICES, USD_TRY). BULUT_UYARI_TL'de ay başına bir kez sesli uyarı verilir;
BULUT_AYLIK_SINIR_TL'ye ulaşılınca ay sonuna kadar bulut kapanır, her şey yerel modelle sürer.
Sınır her çağrıdan ÖNCE bakılır; son çağrı sınırı kendi bedeli kadar aşabilir.
Dosya bozulursa sayaç sıfırlanmış sayılmaz: düzeltilene kadar bulut kapalı kalır.
"""
import json
import os
import threading
import uuid
from datetime import datetime

from core.paths import data_path

_lock = threading.RLock()
MILLION = 1_000_000


class BrokenLedger(RuntimeError):
    pass


def _cfg(name, default):
    import config
    return getattr(config, name, default)


def _now():
    return datetime.now()


def _path():
    return data_path("harcama.json")


def _load():
    path = _path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise BrokenLedger("data/harcama.json okunamıyor") from exc
    if not isinstance(data, dict):
        raise BrokenLedger("data/harcama.json bozuk")
    return data


def _save(data):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _month(data):
    month = data.setdefault(_now().strftime("%Y-%m"), {})
    for key, empty in (("usd", 0.0), ("tl", 0.0), ("modeller", {}), ("sonnet", {}), ("uyarilar", [])):
        month.setdefault(key, empty)
    return month


def limit_tl():
    return float(_cfg("BULUT_AYLIK_SINIR_TL", 250))


# ---------------------------------------------------------------- maliyet
def _price(model):
    """Modelin 1M token fiyatı. Listede yoksa en pahalısı sayılır (eksik hesaplamaktansa fazla)."""
    table = _cfg("CLAUDE_PRICES", {})
    found = [k for k in table if str(model or "").startswith(k)]
    if found:
        return table[max(found, key=len)]
    return max(table.values(), key=lambda p: p["output"])


def _count(usage, name):
    return int(getattr(usage, name, 0) or 0)


def cost_usd(model, usage):
    price = _price(model)
    fresh, read, write = (_count(usage, n) for n in
                          ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    total = (fresh * price["input"] + write * price["cache_write"] + read * price["cache_read"]
             + _count(usage, "output_tokens") * price["output"]) / MILLION
    if price.get("long_over") and fresh + read + write > price["long_over"]:
        total *= price.get("long_factor", 1)
    return total


def _attempts(model, usage):
    """[(model, usage)]: sunucu tarafı yedek model devreye girdiyse her deneme kendi fiyatıyla sayılır."""
    parts = [(getattr(u, "model", None) or model, u) for u in getattr(usage, "iterations", None) or []
             if getattr(u, "type", "") in ("message", "fallback_message")]
    return parts or [(model, usage)]


def record(model, usage):
    """Bir cevabın usage alanlarını aylık kayda işler; maliyeti TL olarak döndürür."""
    attempts = _attempts(model, usage)
    usd = sum(cost_usd(m, u) for m, u in attempts)
    tl = usd * float(_cfg("USD_TRY", 51.4))
    with _lock:
        data = _load()
        month = _month(data)
        month["usd"] = round(month["usd"] + usd, 8)
        month["tl"] = round(month["tl"] + tl, 6)
        for name, u in attempts:
            row = month["modeller"].setdefault(name, {"cagri": 0, "input": 0, "output": 0, "cache_read": 0,
                                                      "cache_write": 0, "usd": 0.0})
            row["cagri"] += 1
            for key, field in (("input", "input_tokens"), ("output", "output_tokens"),
                               ("cache_read", "cache_read_input_tokens"),
                               ("cache_write", "cache_creation_input_tokens")):
                row[key] += _count(u, field)
            row["usd"] = round(row["usd"] + cost_usd(name, u), 8)
        message = _warning(month)
        _save(data)
    if message:
        _announce(message)
    return tl


def _warning(month):
    """Eşik ilk kez geçildiyse söylenecek cümle (ayda bir kez)."""
    limit, warn = limit_tl(), float(_cfg("BULUT_UYARI_TL", 200))
    if month["tl"] >= limit and "sinir" not in month["uyarilar"]:
        month["uyarilar"] += [x for x in ("uyari", "sinir") if x not in month["uyarilar"]]
        return (f"Efendim, bu ayki bulut harcaması {limit:g} liralık sınıra ulaştı. "
                "Ay sonuna kadar her şeyi yerel modelle cevaplayacağım.")
    if month["tl"] >= warn and "uyari" not in month["uyarilar"]:
        month["uyarilar"].append("uyari")
        return (f"Efendim, bu ayki bulut harcaması {month['tl']:.0f} lirayı buldu. "
                f"Sınır {limit:g} lira; ulaşınca yerel modele geçeceğim.")
    return ""


def _announce(message):
    print("[BÜTÇE]", message)
    try:
        from core import events
        events.publish("SAY", message)
    except Exception:
        pass


# ---------------------------------------------------------------- sınırlar
def blocked():
    """Bulut bu ay kapalıysa nedeni, açıksa ""."""
    try:
        with _lock:
            spent = _month(_load())["tl"]
    except BrokenLedger as exc:
        return f"harcama kaydı okunamıyor ({exc}); bütçe bilinmeden bulut kullanılmaz"
    if spent >= limit_tl():
        return f"aylık bulut sınırına ({limit_tl():g} TL) ulaşıldı"
    return ""


def reserve_sonnet(key=None):
    """Günlük Sonnet hakkından bir tane ayırır. Aynı anahtar (ör. yeniden denenen görev) ikinci kez sayılmaz."""
    key = str(key or uuid.uuid4().hex[:12])
    with _lock:
        data = _load()
        month = _month(data)
        today = _now().strftime("%Y-%m-%d")
        used = month["sonnet"].setdefault(today, [])
        if key in used:
            return key
        if len(used) >= int(_cfg("SONNET_DAILY_LIMIT", 3)):
            return None
        used.append(key)
        _save(data)
    return key


def release_sonnet(key):
    """Sonnet hiç cevap veremediyse (internet yok, reddetti…) ayrılan hak geri verilir."""
    with _lock:
        data = _load()
        for used in _month(data)["sonnet"].values():
            if key in used:
                used.remove(key)
                _save(data)
                return


def sonnet_left():
    with _lock:
        used = _month(_load())["sonnet"].get(_now().strftime("%Y-%m-%d"), [])
    return max(0, int(_cfg("SONNET_DAILY_LIMIT", 3)) - len(used))


# ---------------------------------------------------------------- özet
def _tl(value):
    return f"{value:.2f}".replace(".", ",")


def summary():
    """"Bu ay ne kadar harcadım?" cevabı."""
    try:
        with _lock:
            month = _month(_load())
    except BrokenLedger as exc:
        return f"Harcama kaydını okuyamadım ({exc}). Dosya düzelene kadar bulut kapalı, yerel model cevaplıyor."
    limit = limit_tl()
    calls = sum(r["cagri"] for r in month["modeller"].values())
    if not calls:
        return f"Bu ay Claude için hiç harcama yapmadın. Aylık sınır {limit:g} TL."
    names = {}
    for model, row in month["modeller"].items():
        from core.claude import label
        names[label(model)] = names.get(label(model), 0) + row["cagri"]
    detail = ", ".join(f"{name.capitalize()} {n} çağrı" for name, n in sorted(names.items()))
    left = limit - month["tl"]
    tail = (f"{limit:g} TL sınırına {_tl(left)} TL kaldı." if left > 0
            else f"{limit:g} TL sınırı doldu, ay sonuna kadar yerel model cevaplıyor.")
    return (f"Bu ay Claude için {_tl(month['tl'])} TL harcadın ({month['usd']:.3f} dolar): {detail}. {tail} "
            f"Bugün {sonnet_left()} Sonnet hakkın var.")
