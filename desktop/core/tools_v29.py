"""JARVIS v2.9 — yeni araçlar (hatırlatıcı, medya, beyin değiştirme).

v3.2: get_weather burada değil; v3.0'ın hava kartlı get_weather aracı (core/tools.py) kullanılır.

Her araç `tool_registry.register` ile kaydolur; şema TOOLS listesine, çalıştırma
ToolManager.execute'a otomatik bağlanır. Uygulama açma/kapama v2.8 araçlarının
(open_application / close_application) içinde genişletildi — bkz. core/apps.py.
"""
from core.tool_registry import register

WEATHER_KW = (r"\bhava|yağmur|yagmur|kar yağ|sıcaklık|kaç derece|şemsiye|semsiye|rüzgar|rüzgâr|"
              r"soğuk mu|sıcak mı|mont|ceket")
REMINDER_KW = (r"hatırlat|hatirlat|zamanlayıcı|zamanlayici|alarm|sayaç|geri sayım|"
               r"dakika sonra|saat sonra|saniye sonra|uyandır|timer|hatırlatıcı")
MEDIA_KW = (r"\bses(i|ini)?\b|sesi|müzi|muzi|şarkı|sarki|parça|oynat|duraklat|devam ettir|"
            r"sonraki|önceki|sustur|volume|kıs|yükselt|spotify|youtube")
BRAIN_KW = r"claude|gpt|gemini|ollama|yerel model|beyn|beyin|hangi model|model(i|ini)? değiştir"


# ----------------------------------------------------------- hatırlatıcı
@register(
    "set_reminder",
    "Zamanlayıcı ya da hatırlatıcı kur; zamanı gelince JARVIS sesli söyler. Göreli süre için "
    "minutes ('10 dakika sonra' -> 10, '2 saat sonra' -> 120, '30 saniye' -> 0.5), belirli saat "
    "için at ('18:30', 'yarın 09:00' ya da 'YYYY-AA-GG SS:DD'; bugünün tarihi bağlamda yazıyor). "
    "message: ne hatırlatılacak, kısa.",
    {"type": "object", "required": ["message"], "properties": {
        "message": {"type": "string"},
        "minutes": {"type": "number"},
        "at": {"type": "string"}}},
    keywords=REMINDER_KW)
def set_reminder(args):
    from core import reminders
    try:
        item = reminders.service().add(args.get("message"), args.get("minutes"), args.get("at"))
    except ValueError as exc:
        return str(exc)
    return (f"Hatırlatıcı kuruldu ({item['id']}): {reminders.when_text(item['due'])} — "
            f"{item['message']}")


@register(
    "manage_reminders",
    "Kurulu hatırlatıcıları ve zamanlayıcıları listele ya da iptal et. action=list | cancel. cancel için target: "
    "hatırlatıcı kimliği, mesajdan bir kelime ya da hepsi için 'all'.",
    {"type": "object", "required": ["action"], "properties": {
        "action": {"type": "string", "enum": ["list", "cancel"]},
        "target": {"type": "string"}}},
    keywords=REMINDER_KW + r"|iptal")
def manage_reminders(args):
    from core import reminders
    svc = reminders.service()
    if args.get("action") == "cancel":
        n = svc.cancel(args.get("target") or "")
        return f"{n} hatırlatıcı iptal edildi." if n else "Eşleşen hatırlatıcı bulunamadı."
    items = svc.list()
    if not items:
        return "Kurulu hatırlatıcı yok."
    return "Hatırlatıcılar:\n" + "\n".join(
        f"- ({x['id']}) {reminders.when_text(x['due'])}: {x['message'] or x.get('length', '') + ' zamanlayıcı'}"
        for x in items)


# ------------------------------------------------------------------ medya
@register(
    "media_control",
    "Bilgisayarın sesini ve çalan müziği/videoyu kontrol et (medya tuşları). action: "
    "play_pause, next, previous, mute, volume_up, volume_down, set_volume. set_volume için "
    "level (0-100); volume_up/down için amount (yüzde, varsayılan 10).",
    {"type": "object", "required": ["action"], "properties": {
        "action": {"type": "string", "enum": ["play_pause", "next", "previous", "mute",
                                              "volume_up", "volume_down", "set_volume"]},
        "level": {"type": "integer"},
        "amount": {"type": "integer"}}},
    keywords=MEDIA_KW)
def media_control(args):
    from core import media
    return media.control(args.get("action"), args.get("level"), args.get("amount"))


# ----------------------------------------------------------------- beyin
@register(
    "set_brain",
    "JARVIS'in ana beynini (cevap veren yapay zekâ) değiştirir. Kullanıcı 'Claude ile cevap ver', "
    "'Claude'a geç', 'GPT kullan', 'yerel modele dön' dediğinde MUTLAKA bu aracı çağır; araç "
    "çağrılmadan beyin değişmez, sadece 'değiştiriyorum' demek işe yaramaz. provider: anthropic "
    "(Claude), openai (GPT), gemini, ollama (yerel).",
    {"type": "object", "required": ["provider"], "properties": {
        "provider": {"type": "string", "enum": ["anthropic", "openai", "gemini", "ollama"]}}},
    keywords=BRAIN_KW)
def set_brain(args):
    from core import providers
    prov = str(args.get("provider") or "").strip().lower()
    prov = {"claude": "anthropic", "gpt": "openai", "chatgpt": "openai", "yerel": "ollama",
            "local": "ollama"}.get(prov, prov)
    if prov not in providers.PROVIDERS:
        return "Bilinmeyen beyin. Seçenekler: Claude, GPT, Gemini, yerel."
    if not providers.has_key(prov):
        return (f"{providers.LABEL[prov]} için API anahtarı girilmemiş. HUD → AYARLAR → YAPAY ZEKA "
                f"bölümünden anahtarı girin, sonra tekrar söyleyin.")
    providers.set_brain_provider(prov)
    model = "yerel " + _local_model() if prov == "ollama" else providers.model_for(prov)
    return f"Ana beyin artık {providers.LABEL[prov]} ({model}). Bir sonraki cevaptan itibaren geçerli."


# ----------------------------------------------------------------- harcama (v3.4)
@register(
    "get_spending",
    "Bu ay Claude (bulut) için ne kadar harcandığını, aylık sınıra ne kadar kaldığını ve bugünkü Sonnet hakkını söyler.",
    {"type": "object", "properties": {}},
    keywords=r"harcad|harcama|bütçe|bulut sınır|kaç para gitti")
def get_spending(args):
    from core import spending
    return spending.summary()


def _local_model():
    import config
    return str(getattr(config, "MODEL", "model"))


def brain_line():
    """Beyne bağlam: şu an hangi model cevap veriyor (sorulursa doğru söylesin)."""
    try:
        from core import providers
        prov = providers.brain_provider()
        if prov != "ollama" and providers.has_key(prov):
            return f"ŞU AN CEVAP VEREN BEYİN: {providers.LABEL[prov]} ({providers.model_for(prov)})"
        return f"ŞU AN CEVAP VEREN BEYİN: YEREL ({_local_model()} / Ollama)"
    except Exception:
        return ""
