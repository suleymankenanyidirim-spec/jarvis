"""WiFi cihazları (v3.5): kask kontrolünün genel hali. Cihazlar data/cihazlar.json'da tanımlanır:

    [{"ad": "masa lambası", "ip": "192.168.1.50", "komutlar": ["ac", "kapat"]}]

Cihaz iki adres sunar (örnek: JARVIS_Cihaz_Ornek/JARVIS_Cihaz_Ornek.ino): /cmd?c=KOMUT ve /durum.
Yalnızca listede yazan komut gönderilir; IP yerel ağda olmalıdır. Kask config.py'de ayarlıysa "kask" adıyla listededir.
"""
import ipaddress
import json
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from core.paths import data_path
from core.turkish import fold

_ASCII = str.maketrans("çğöşü", "cgosu")
_STATUS_RE = re.compile(r"\b(?:acik|kapali|calisiyor) mi\b|\bdurum")


class DeviceError(ValueError):
    """Mesajı kullanıcıya söylenebilir."""


def _cfg(name, default):
    import config
    return getattr(config, name, default)


def _key(text):
    """"Lambayı AÇ" -> "lambayi ac": komutlar Türkçe harfsiz yazılır."""
    return fold(text).translate(_ASCII).strip()


def load():
    """Tanımlı cihazlar: [{"ad", "ip", "komutlar"}]."""
    path, out, data = data_path("cihazlar.json"), [], []
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise DeviceError("data/cihazlar.json okunamadı; JSON yazımını kontrol et.") from exc
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or not str(item.get("ad") or "").strip():
            continue
        commands = item.get("komutlar")
        out.append({"ad": str(item["ad"]).strip(), "ip": str(item.get("ip") or "").strip(),
                    "komutlar": [str(c).strip() for c in commands if str(c).strip()]
                    if isinstance(commands, list) else []})
    if (_cfg("HELMET_WIFI_IP", "") or _cfg("HELMET_BT_PORT", "")) and not any(_key(d["ad"]) == "kask" for d in out):
        out.append({"ad": "kask", "ip": "", "komutlar": ["ac", "kapat"], "kask": True})
    return out


def _find(name, items):
    if not items:
        raise DeviceError("Tanımlı cihaz yok. data/cihazlar.json dosyasına cihazın adını, IP adresini ve izinli "
                          "komutlarını yaz (örnek: cihazlar.ornek.json).")
    key = _key(name)
    found = ([d for d in items if _key(d["ad"]) == key]
             or [d for d in items if key and (key in _key(d["ad"]) or _key(d["ad"]) in key)])
    if len(found) != 1:
        raise DeviceError(("Hangi cihaz? " if found else f"'{name}' adında bir cihaz yok. ")
                          + "Cihazlar: " + ", ".join(d["ad"] for d in found or items))
    return found[0]


def _local_ip(text):
    host, _, port = text.partition(":")
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return address.is_private and not address.is_loopback and (not port or port.isdigit())


def _get(device, path, params=None):
    if not _local_ip(device["ip"]):
        raise DeviceError(f"{device['ad']} için geçerli bir yerel IP yazılmamış (data/cihazlar.json).")
    try:
        r = requests.get(f"http://{device['ip']}{path}", params=params, timeout=float(_cfg("DEVICE_TIMEOUT", 3)),
                         allow_redirects=False)
    except Exception:
        raise DeviceError(f"{device['ad']} cihazına ulaşılamadı. Açık ve aynı WiFi ağında mı?") from None
    if r.status_code != 200:
        raise DeviceError(f"{device['ad']} isteği kabul etmedi (HTTP {r.status_code}).")
    return " ".join(r.text.split())[:200]


def control(name, command):
    device = _find(name, load())
    match = next((c for c in device["komutlar"] if _key(c) == _key(command)), None)
    if match is None:
        return (f"'{command}' komutu {device['ad']} için izinli değil, gönderilmedi. İzinli komutlar: "
                + (", ".join(device["komutlar"]) or "yok"))
    if device.get("kask"):
        from core.helmet import HelmetController
        helmet = HelmetController()
        return f"{device['ad']}: {helmet.ac() if match == 'ac' else helmet.kapat()}"
    return f"{device['ad']}: {_get(device, '/cmd', {'c': match}) or 'tamam'}"


def _status(device):
    try:
        if device.get("kask"):
            from core.helmet import HelmetController
            return f"{device['ad']}: {HelmetController().durum()}"
        return f"{device['ad']}: {_get(device, '/durum') or 'cevap boş'}"
    except DeviceError as exc:
        return str(exc)


def status(name=""):
    items = load()
    if str(name or "").strip() or not items:
        items = [_find(name, items)]
    with ThreadPoolExecutor(max_workers=min(8, len(items))) as pool:
        lines = list(pool.map(_status, items))
    return "\n".join(f"{line} (komutlar: {', '.join(d['komutlar']) or 'yok'})" for line, d in zip(lines, items))


def _in_text(device, words):
    """Ad çekim ekiyle de geçebilir: "lambası" -> "lambasını", "kitaplık" -> "kitaplığı"."""
    parts = re.findall(r"\w+", _key(device["ad"]))
    return bool(parts) and all(any(w.startswith(p[:-1] if len(p) > 4 else p) for w in words) for p in parts)


def mentioned(text):
    """Cümlede adı geçen tanımlı cihazlar (kask hariç: onun kendi komutu var)."""
    words = re.findall(r"\w+", _key(text))
    try:
        return [d for d in load() if not d.get("kask") and _in_text(d, words)]
    except DeviceError:
        return []


def direct(text):
    """"masa lambasını aç" / "masa lambası açık mı" -> (araç, parametreler); emin değilse None (model karar verir)."""
    low = _key(text)
    found = mentioned(text) if len(low) <= 80 else []
    if len(found) != 1:
        return None
    if _STATUS_RE.search(low):
        return "device_status", {"device": found[0]["ad"]}
    words = re.findall(r"\w+", low)
    commands = [c for c in found[0]["komutlar"] if _key(c) in words]
    if len(commands) != 1:
        return None
    return "device_control", {"device": found[0]["ad"], "command": commands[0]}
