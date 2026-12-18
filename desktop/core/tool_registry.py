"""JARVIS v2.9 — araç kaydı ve konuya göre araç seçimi.

Yeni araç eklemek için tek yer:

    @register("arac_adi", "Ne yaptığı (modele gider).",
              {"type": "object", "properties": {...}},
              keywords=r"anahtar|kelime")
    def arac_adi(args):
        return "sonuç metni"

`ToolManager.execute` önce buraya bakar; şemalar `TOOLS` listesine otomatik eklenir.

Konuya göre seçim (`select`): küçük yerel modele (qwen3:8b) 40 aracın hepsi gidince
hangisini seçeceğini şaşırıyor. Bu yüzden yerel beyne yalnızca her zaman gereken
çekirdek araçlar + kullanıcının cümlesiyle ilgili araçlar gönderilir. Bulut
beyinler (Claude / GPT / Gemini) hepsini görür.
"""
import re

from core.turkish import tr_lower

_REGISTRY = {}

# Her mesajda gönderilen çekirdek araçlar.
CORE = ("web_search", "open_application", "close_application", "save_memory",
        "run_background_task", "start_planned_task")

# v2.8'den gelen (tools.py'de elle tanımlı) araçların konu kelimeleri.
LEGACY_KEYWORDS = {
    "open_folder": r"klasör|klasor|dosya|masaüst|masaust|belgeler|indirilen",
    "open_file": r"dosya|belge|pdf|resim|fotoğraf|video",
    "open_url": r"http|www\.|\.com|site|adres|link|bağlantı",
    "get_system_info": r"sistem|cpu|işlemci|ram|bellek|disk|sıcaklı|windows",
    "get_jarvis_status": r"jarvis|özellik|neler yapabil|kurulu|çalışıyor mu",
    "forget_memory": r"unut|sil",
    "helmet_control": r"kask|zırh|zirh|vizör|vizor|maske",
    "camera_control": r"kamera|görün|yüz ifade|jest|beni gör",
    "list_background_tasks": r"görev|arka plan|ne durumda",
    "get_background_task": r"görev|arka plan|ne durumda",
    "council_consult": r"konsey|danış|uzman|fikir al",
    "stage_self_update": r"güncelle|update|manifest",
    "look_at_screen": r"ekran|bu hata|burada ne|şuna bak|görüyor mu",
    "computer_task": r"bilgisayar|tıkla|benim yerime|benim için|ekranda|uygulamada|sitede",
    "stop_computer_task": r"durdur|dur|iptal|vazgeç",
    "list_windows": r"pencere",
    "focus_window": r"pencere|öne getir|geç",
    "keyboard_type": r"yaz|klavye",
    "keyboard_press": r"tuş|bas|kısayol|enter|ctrl|alt\+|win\+",
    "mouse_click": r"tıkla|fare|mouse|klik",
    "save_screenshot": r"ekran görüntü|screenshot|ss al",
    "browser_search": r"tarayıcı|internet|araştır|site|sayfa",
    "browser_visit": r"tarayıcı|site|sayfa|url|http|www\.",
    "clipboard_copy": r"pano|kopyala",
    "clipboard_read": r"pano|kopyala|yapıştır",
    "copy_selected_text": r"seçili|kopyala",
    "paste_clipboard": r"yapıştır|pano",
    "paste_text": r"yapıştır|pano",
}


class Tool:
    def __init__(self, name, description, parameters, handler, keywords=None):
        self.name = name
        self.description = description
        self.parameters = parameters or {"type": "object", "properties": {}}
        self.handler = handler
        # re.I KULLANMA: Python'da ı/i/İ/I birbirine eşleşir ("nasılsın" -> "sil"); metin zaten tr_lower.
        self.keywords = re.compile(keywords) if keywords else None

    def schema(self):
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": self.parameters}}


def register(name, description, parameters=None, keywords=None):
    def deco(fn):
        _REGISTRY[name] = Tool(name, description, parameters, fn, keywords)
        return fn
    return deco


def has(name):
    return name in _REGISTRY


def names():
    return list(_REGISTRY)


def schemas():
    return [t.schema() for t in _REGISTRY.values()]


def execute(name, args):
    tool = _REGISTRY.get(name)
    if tool is None:
        raise KeyError(name)
    return tool.handler(args or {})


def _keyword_re(name):
    tool = _REGISTRY.get(name)
    if tool is not None:
        return tool.keywords
    pattern = LEGACY_KEYWORDS.get(name)
    return re.compile(pattern) if pattern else None


def matching(text):
    """Cümleyle konu kelimesi eşleşen araç adları (çekirdek araçlar hariç)."""
    low = tr_lower(text)
    out = []
    for name in list(_REGISTRY) + list(LEGACY_KEYWORDS):
        rx = _keyword_re(name)
        if rx is not None and rx.search(low) and name not in out:
            out.append(name)
    return out


def specific_intent(text):
    """v2.9 araçlarından biri (hava, hatırlatıcı, medya, beyin) cümleye uyuyor mu?"""
    return any(name in _REGISTRY for name in matching(text))


def select(tools, text):
    """Yerel model için: çekirdek araçlar + konuyla ilgili araçlar (sıra korunur)."""
    wanted = set(CORE) | set(matching(text))
    return [t for t in tools if t.get("function", {}).get("name") in wanted]
