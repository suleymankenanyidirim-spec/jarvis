"""JARVIS v3.5 — saat, zamanlayıcı, hesap, dosya ve cihaz araçları (kayıt: core/tool_registry.py)."""
from core.tool_registry import register
from core.tools_v29 import REMINDER_KW

_FILE = r"(?:dosya|belge|pdf|rapor|\.(?:pdf|txt|md|csv|json|docx?|xlsx?|py|ino)\b)\w*"
_GAP = r"\W+(?:\w+\W+){0,3}?"


@register(
    "get_time",
    "Türkiye'deki saat, tarih ve gün. until verilirse o güne kaç gün kaldığını da söyler. until'e kullanıcının "
    "söylediği günü aynen yaz, tarihe çevirme ('yılbaşı', '29 Ekim'). Kaç gün kaldığını kendin hesaplama.",
    {"type": "object", "properties": {"until": {"type": "string"}}},
    keywords=r"saat kaç|günlerden|ayın kaçı|tarihi? ne\b|kaç gün|kaç hafta|ne kadar (?:kaldı|var)")
def get_time(args):
    from core import clock
    try:
        return clock.describe(args.get("until"))
    except ValueError as exc:
        return str(exc)


@register(
    "set_timer",
    "Geri sayım kurar; süre dolunca JARVIS sesli söyler ve telefona bildirim gider. '10 dakikalık zamanlayıcı kur' "
    "-> minutes=10. Bir işi ya da saati hatırlatmak için set_reminder kullan.",
    {"type": "object", "properties": {
        "hours": {"type": "number"}, "minutes": {"type": "number"}, "seconds": {"type": "number"},
        "label": {"type": "string", "description": "ne için, kısa (isteğe bağlı)"}}},
    keywords=REMINDER_KW + r"|süre tut|(?:dakika|saniye|saat)lık")
def set_timer(args):
    from core import reminders
    try:
        minutes = (float(args.get("hours") or 0) * 60 + float(args.get("minutes") or 0)
                   + float(args.get("seconds") or 0) / 60)
        item = reminders.service().add(args.get("label"), minutes, kind="timer")
    except (TypeError, ValueError, OverflowError):
        return "Süreyi anlayamadım; sıfırdan büyük bir süre söyle (örneğin 10 dakika)."
    return f"{item['length']} zamanlayıcı kuruldu ({item['id']}), bitiş: {reminders.when_text(item['due'])}."


@register(
    "calculate",
    "Kesin hesap ve birim çevirme. Sayısal sonucu kafadan verme, bunu kullan. expression örnekleri: '1250,5*3', "
    "'200 %15' (200'ün yüzde 15'i), '150 + %20', 'karekök(2)', '5 km'. Birim çevirirken to_unit: 'm', 'kg', 'f'. "
    "Ondalık için virgül kullan.",
    {"type": "object", "required": ["expression"], "properties": {
        "expression": {"type": "string"}, "to_unit": {"type": "string"}}},
    keywords=r"hesapla|kaç eder|kaç yapar|yüzde\s*\d|%\s*\d|\d\s*%|\d\s*[+*/x×÷^]\s*\d|\d\s+-\s+\d|karekök"
             r"|\d\s*(?:kere|çarpı|bölü|artı|eksi)\s*\d|\d\s*\w+\s+kaç\s+\w+")
def calculate(args):
    from core import calculator
    try:
        return calculator.calculate(args.get("expression"), args.get("to_unit"))
    except ValueError as exc:
        return str(exc)


@register(
    "find_file",
    "Masaüstü, Belgeler, İndirilenler ve bilgi deposunda ada göre dosya arar; tam yolları verir. Açmak için sonucu "
    "open_file'a, okumak ya da özetlemek için read_file'a ver.",
    {"type": "object", "required": ["name"], "properties": {
        "name": {"type": "string", "description": "dosya adı ya da adından kelimeler"}}},
    keywords=_FILE + _GAP + r"(?:bul|ara|nerede|aç|oku|özetle)\b")
def find_file(args):
    from core import files
    hits = files.find(args.get("name"))
    return "Bulunan dosyalar:\n" + "\n".join(f"- {p}" for p in hits) if hits else "Bu ada uyan dosya bulamadım."


@register(
    "read_file",
    "İzinli klasörlerdeki bir dosyayı (PDF, metin, csv, kod) okur; sonra kullanıcıya özetle ya da sorusunu cevapla. "
    "path: dosya adı ya da find_file'ın verdiği tam yol. Uzun dosyada devamı için start.",
    {"type": "object", "required": ["path"], "properties": {
        "path": {"type": "string"}, "start": {"type": "integer"}}},
    keywords=_FILE + _GAP + r"(?:oku|özetle|anlat|incele|yazıyor)\b")
def read_file(args):
    from core import files
    return files.read(args.get("path"), args.get("start"))


@register(
    "device_control",
    "data/cihazlar.json'da tanımlı bir WiFi cihazına (ESP32) izinli bir komut gönderir. Cihazı ya da komutlarını "
    "bilmiyorsan önce device_status çağır.",
    {"type": "object", "required": ["device", "command"], "properties": {
        "device": {"type": "string"}, "command": {"type": "string"}}},
    keywords=r"\bcihaz|\bröle")
def device_control(args):
    from core import devices
    try:
        return devices.control(args.get("device"), args.get("command"))
    except ValueError as exc:
        return str(exc)


@register(
    "device_status",
    "Tanımlı WiFi cihazlarının durumunu ve izinli komutlarını söyler. device boşsa hepsi.",
    {"type": "object", "properties": {"device": {"type": "string"}}},
    keywords=r"\bcihaz|\bröle")
def device_status(args):
    from core import devices
    try:
        return devices.status(args.get("device"))
    except ValueError as exc:
        return str(exc)
