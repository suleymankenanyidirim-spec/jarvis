import os
import shutil
import subprocess
import webbrowser
from pathlib import Path

from core.web import WebResearcher
from core.browser import BrowserAgent
from core.helmet import HelmetController
from core.updater import SelfUpdater
from core.paths import data_path
from core import tool_registry
from core import tools_v29  # noqa: F401  (v2.9 araçlarını kaydeder)
from core import tools_v35  # noqa: F401  (v3.5: saat, zamanlayıcı, hesap, dosya, cihaz)

APP_ALIASES = {
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "discord": "Discord.exe",
    "steam": "steam.exe",
    "spotify": "Spotify.exe",
    "notepad": "notepad.exe",
    "notepad++": "notepad++.exe",
    "calculator": "calc.exe",
    "hesap makinesi": "calc.exe",
    "explorer": "explorer.exe",
    "dosya gezgini": "explorer.exe",
    "vscode": "code.exe",
    "visual studio code": "code.exe",
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Bilgisayarda kurulu herhangi bir uygulamayı adıyla aç (Başlat Menüsü'ndeki her şey: Bambu Studio, Spotify, Steam, Word, Ayarlar...). app: uygulamanın adı, ek almadan ('Bambu Studio'yu aç' -> 'Bambu Studio'). Yalnızca kullanıcı açmasını istediğinde kullan.",
            "parameters": {
                "type": "object",
                "required": ["app"],
                "properties": {"app": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "close_application",
            "description": "Çalışan bir uygulamayı adıyla kapat (nazikçe; kaydedilmemiş iş varsa uygulama sorar). Yalnızca kullanıcı açıkça kapatmasını istediğinde kullan.",
            "parameters": {
                "type": "object",
                "required": ["app"],
                "properties": {"app": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_folder",
            "description": "Yalnızca Masaüstü, Belgeler veya İndirilenler klasörünü aç.",
            "parameters": {
                "type": "object",
                "required": ["folder"],
                "properties": {"folder": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_file",
            "description": "Masaüstü, Belgeler veya İndirilenler altındaki belirli bir dosyayı aç.",
            "parameters": {
                "type": "object",
                "required": ["path"],
                "properties": {"path": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": "Kullanıcının açıkça istediği http/https adresini tarayıcıda aç.",
            "parameters": {
                "type": "object",
                "required": ["url"],
                "properties": {"url": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_info",
            "description": "CPU, RAM, disk ve Windows bilgisi getir.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "İnternette araştırma yapıp başlık, özet ve URL içeren sonuçlar döndür.",
            "parameters": {
                "type": "object",
                "required": ["query"],
                "properties": {"query": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Kullanıcı açıkça bir bilgiyi hatırlamamı istediğinde kalıcı hafızaya kaydet.",
            "parameters": {
                "type": "object",
                "required": ["memory"],
                "properties": {"memory": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget_memory",
            "description": "Kullanıcı açıkça bir bilgiyi unutmamı istediğinde ilgili hafızayı pasifleştir.",
            "parameters": {
                "type": "object",
                "required": ["phrase"],
                "properties": {"phrase": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "helmet_control",
            "description": "Iron Man kaskini WiFi/Bluetooth uzerinden kontrol eder. ac/kapat: vizoru acar/kapatir (yalnizca kullanici acikca isterse). durum: kaskin/zirhin durumunu sorar ve ekranda donen zirh hologramini gosterir (kullanici kaskin/zirhin durumunu sordugunda kullan).",
            "parameters": {
                "type": "object",
                "required": ["action"],
                "properties": {
                    "action": {"type": "string", "enum": ["ac", "kapat", "durum"]}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "camera_control",
            "description": "JARVIS kamerasini acar/kapatir (el takibi, jestler, yuz ifadesi) ya da kameranin son gordugunu (duygu, jest) soyler. genis: tam ekran kamera (tum vucut iskeleti + elle yonetilen 3B kup). Kullanici kamerayi acmani/kapatmani ya da nasil gorundugunu sordugunda kullan.",
            "parameters": {
                "type": "object",
                "required": ["action"],
                "properties": {
                    "action": {"type": "string", "enum": ["ac", "genis", "kapat", "durum"]}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_background_task",
            "description": "Uzun sürecek araştırma, analiz veya çözüm işini arka planda başlat; kullanıcı konuşmaya devam edebilir.",
            "parameters": {
                "type": "object",
                "required": ["title", "prompt"],
                "properties": {"title":{"type":"string"}, "prompt":{"type":"string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_background_tasks",
            "description": "Arka plandaki ve tamamlanmış JARVIS görevlerini listele.",
            "parameters": {"type":"object","properties":{}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_background_task",
            "description": "Bir arka plan görevinin durumunu ve sonucunu getir.",
            "parameters": {
                "type":"object","required":["task_id"],
                "properties":{"task_id":{"type":"string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "council_consult",
            "description": "Zor veya uzmanlık gerektiren bir konuda AI Konseyinden görüş al ve yerel JARVIS ile sonucu sentezle.",
            "parameters": {
                "type":"object","required":["prompt","task_type"],
                "properties":{
                    "prompt":{"type":"string"},
                    "task_type":{"type":"string","enum":["general","kod","araştır","web","analiz"]},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stage_self_update",
            "description": "Güvenilir bir manifest URL'sindeki JARVIS güncellemesini indirir, SHA-256 doğrular ve bir sonraki açılışa hazırlar. Çalışan dosyaların üstüne yazmaz.",
            "parameters": {
                "type":"object","required":["manifest_url"],
                "properties":{"manifest_url":{"type":"string"}},
            },
        },
    },


    # ---- v2.8.2: ekranı görme ve bilgisayar kontrolü (core/computer.py)
    {"type": "function", "function": {"name": "look_at_screen", "description": "Kullanicinin ekraninin goruntusunu alip gorsel modele gosterir ve ne gordugunu anlatir. Kullanici 'ekranima bak', 'ekranda ne var', 'bu hata ne' gibi seyler sordugunda kullan.", "parameters": {"type": "object", "properties": {"question": {"type": "string", "description": "Ekran hakkinda sorulacak soru (bos olabilir)"}}}}},
    {"type": "function", "function": {"name": "computer_task", "description": "Kullanicinin bilgisayarini onun adina adim adim kullanir: ekrana bakar, tiklar, yazar, tus basar; hedefe ulasana kadar tekrarlar (arka planda). Kullanici bilgisayarda bir sey yapmani istediginde ve bunu baska bir aracla yapamiyorsan kullan. Sifre, odeme, gonderme, silme gibi adimlarda durup sorar.", "parameters": {"type": "object", "required": ["goal"], "properties": {"goal": {"type": "string", "description": "Ulasilacak hedef, orn: 'Spotify'da lo-fi calma listesini ac ve cal'"}}}}},
    {"type": "function", "function": {"name": "stop_computer_task", "description": "Calisan bilgisayar gorevini durdurur.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "list_windows", "description": "Bilgisayarda acik pencerelerin basliklarini listeler.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "focus_window", "description": "Basliginda verilen kelime gecen pencereyi one getirir.", "parameters": {"type": "object", "required": ["title"], "properties": {"title": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "keyboard_type", "description": "Aktif pencereye metin yazar. Yalnizca kullanici bir yere yazmani istediginde kullan.", "parameters": {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "keyboard_press", "description": "Tus ya da kisayol basar, orn 'enter', 'ctrl+s', 'alt+tab', 'win+d'. Yalnizca kullanici isterse.", "parameters": {"type": "object", "required": ["keys"], "properties": {"keys": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "mouse_click", "description": "Ekrandaki (x, y) pikseline tiklar (1920x1080 ekran koordinati). Konumu bilmiyorsan computer_task kullan.", "parameters": {"type": "object", "required": ["x", "y"], "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right", "double"]}}}}},
    {"type": "function", "function": {"name": "save_screenshot", "description": "Ekranin goruntusunu data/ klasorune kaydeder.", "parameters": {"type": "object", "properties": {}}}},
    {"type":"function","function":{"name":"get_jarvis_status","description":"JARVIS özelliklerinin gerçekten kurulu ve erişilebilir olup olmadığını kontrol et.","parameters":{"type":"object","properties":{}}}},
    {"type":"function","function":{"name":"start_planned_task","description":"Çok adımlı veya uzun sürecek hedefi JARVIS planlayıcısına ver. Planı kendi oluşturur, arka planda yürütür ve başarısız adımları düzeltip tekrar dener.","parameters":{"type":"object","required":["title","goal"],"properties":{"title":{"type":"string"},"goal":{"type":"string"}}}}},
    {"type":"function","function":{"name":"browser_search","description":"Gerçek Chrome/Chromium tarayıcı motoruyla web araması yap ve sayfadaki sonuçları oku.","parameters":{"type":"object","required":["query"],"properties":{"query":{"type":"string"}}}}},
    {"type":"function","function":{"name":"browser_visit","description":"Gerçek tarayıcıyla bir URL'yi aç ve sayfanın görünen metnini oku.","parameters":{"type":"object","required":["url"],"properties":{"url":{"type":"string"}}}}},
    {"type":"function","function":{"name":"clipboard_copy","description":"Verilen metni Windows panosuna kopyala. Kullanıcı bir metni kopyalamasını açıkça istediğinde kullan.","parameters":{"type":"object","required":["text"],"properties":{"text":{"type":"string"}}}}},
    {"type":"function","function":{"name":"clipboard_read","description":"Windows panosundaki mevcut metni oku.","parameters":{"type":"object","properties":{}}}},
    {"type":"function","function":{"name":"copy_selected_text","description":"Aktif pencerede seçili metni Ctrl+C ile panoya kopyala ve metni geri döndür. Kullanıcı açıkça seçili metni kopyalamanı istediğinde kullan.","parameters":{"type":"object","properties":{}}}},
    {"type":"function","function":{"name":"paste_clipboard","description":"Windows panosundaki içeriği aktif pencereye Ctrl+V ile yapıştır. Kullanıcı açıkça yapıştırmanı istediğinde kullan.","parameters":{"type":"object","properties":{"press_enter":{"type":"boolean","description":"Yapıştırmadan sonra Enter'a basılsın mı?"}}}}},
    {"type":"function","function":{"name":"paste_text","description":"Verilen metni panoya kopyala ve aktif pencereye Ctrl+V ile yapıştır. Kullanıcı açıkça bir metni bir uygulamaya yapıştırmanı istediğinde kullan.","parameters":{"type":"object","required":["text"],"properties":{"text":{"type":"string"},"press_enter":{"type":"boolean","description":"Yapıştırmadan sonra Enter'a basılsın mı?"}}}}},
    # v3.0: hava durumu (Open-Meteo, ücretsiz) — HUD'da hava kartı açılır
    {"type":"function","function":{"name":"get_weather","description":"Bir yerin güncel hava durumunu (sıcaklık, yağış, rüzgar) getir. Yer verilmezse kullanıcının şehri.","parameters":{"type":"object","properties":{"place":{"type":"string"},"tomorrow":{"type":"boolean"}}}}},
    # v2.8: bilgi deposu (D:/JARVIS_Bilgi)
    {"type":"function","function":{"name":"knowledge_search","description":"Kullanıcının bilgisayarındaki bilgi deposunda (kendi notları ve dosyaları) ara. Kullanıcıya özel bilgiler için web'den önce bunu kullan.","parameters":{"type":"object","required":["query"],"properties":{"query":{"type":"string"}}}}},
    {"type":"function","function":{"name":"knowledge_save","description":"Bir bilgiyi kullanıcının bilgi deposuna not olarak kaydet. Yalnızca kullanıcı açıkça depoya/kaydetmeye dediğinde kullan.","parameters":{"type":"object","required":["text"],"properties":{"text":{"type":"string"},"title":{"type":"string"}}}}},
]

# v2.9: kayıt sistemindeki araçlar (core/tools_v29.py)
TOOLS.extend(tool_registry.schemas())

# v2.6: tüm araç adları ve telefondan varsayılan olarak kapalı olanlar (config.PHONE_ALLOWED_TOOLS bunların dışındakiler).
TOOL_NAMES = tuple(t["function"]["name"] for t in TOOLS)
# v3.2: kamera hattının bilgisayarı/ekranı/kamerayı kullanan araçları da telefondan varsayılan kapalı.
PHONE_BLOCKED_BY_DEFAULT = ("close_application", "paste_text", "paste_clipboard", "stage_self_update",
                            "computer_task", "keyboard_type", "keyboard_press", "mouse_click", "focus_window",
                            "look_at_screen", "save_screenshot", "camera_control", "set_brain",
                            # v3.5: cihaz komutu ve dosya içeriği; açmak için PHONE_ALLOWED_TOOLS'a ekle
                            "device_control", "read_file")


class ToolManager:
    def __init__(self, memory):
        self.memory = memory
        self.web = WebResearcher()
        self.browser = BrowserAgent()
        self.helmet = HelmetController()
        self.updater = SelfUpdater()

    def execute(self, name, args):
        try:
            if tool_registry.has(name):
                return tool_registry.execute(name, args)
            if name == "open_application":
                return self._open_application(args.get("app", ""))
            if name == "close_application":
                return self._close_application(args.get("app", ""))
            if name == "open_folder":
                return self._open_folder(args.get("folder", ""))
            if name == "open_file":
                return self._open_file(args.get("path", ""))
            if name == "open_url":
                return self._open_url(args.get("url", ""))
            if name == "get_system_info":
                return self._system_info()
            if name == "get_jarvis_status":
                return self._jarvis_status()
            if name == "web_search":
                results, error = self.web.search(args.get("query", ""))
                if error:
                    return "WEB_ERROR: " + error
                return self.web.context(results)
            if name == "save_memory":
                return "Hafıza kaydedildi." if self.memory.save_memory(args.get("memory", "")) else "Bu bilgi zaten hafızada."
            if name == "forget_memory":
                return f"{self.memory.forget_memory(args.get('phrase', ''))} hafıza kaydı unutuldu."
            if name == "get_weather":
                from core import weather
                w = weather.get_weather(args.get("place", ""), bool(args.get("tomorrow", False)))
                self.last_visual = weather.visual(w)
                return weather.summary(w)
            if name in ("knowledge_search", "knowledge_save"):
                kb = getattr(self, "knowledge", None)
                if kb is None:
                    return "Bilgi deposu kapalı (KNOWLEDGE_ENABLED)."
                if name == "knowledge_save":
                    return "Bilgi deposuna kaydedildi: " + kb.add_note(args.get("text", ""), args.get("title", ""))
                hits = kb.search(args.get("query", ""))
                return kb.context(hits) if hits else "BİLGİ_DEPOSUNDA_YOK: bu konuda kayıt bulunamadı."
            if name == "helmet_control":
                action = args.get("action", "")
                if action == "ac":
                    return self.helmet.ac()
                if action == "kapat":
                    return self.helmet.kapat()
                if action == "durum":
                    status = self.helmet.durum()
                    from core import events
                    events.publish("HOLOGRAM", status)
                    return status + " (Ekranda zırh hologramı gösteriliyor.)"
                return "Geçersiz kask komutu."
            if name == "camera_control":
                from core import events
                action = args.get("action", "")
                if action in ("ac", "genis", "kapat"):
                    events.publish("CAMERA", action)
                    return {"ac": "Kamera açılıyor.", "genis": "Geniş kamera açılıyor.",
                            "kapat": "Kamera kapatılıyor."}[action]
                st = events.STATE
                if not st.get("camera_on"):
                    return "Kamera şu an kapalı."
                return (f"Kamera açık. Yüz ifadesi: {st.get('emotion') or 'belirsiz'}. "
                        f"Son jest: {st.get('gesture') or 'yok'}. "
                        f"Masaüstü kontrolü: {'açık' if st.get('control_mode') else 'kapalı'}.")
            if name == "run_background_task":
                # ToolManager receives a callback from JarvisBrain after initialization.
                runner = getattr(self, "background_runner", None)
                if not runner:
                    return "Arka plan yöneticisi hazır değil."
                return runner(args.get("title","Görev"), args.get("prompt",""))
            if name == "list_background_tasks":
                getter = getattr(self, "task_lister", None)
                return getter() if getter else "Görev yöneticisi hazır değil."
            if name == "get_background_task":
                getter = getattr(self, "task_getter", None)
                return getter(args.get("task_id","")) if getter else "Görev yöneticisi hazır değil."
            if name == "council_consult":
                council = getattr(self, "council_runner", None)
                return council(args.get("prompt",""), args.get("task_type","general")) if council else "AI Konseyi hazır değil."
            if name == "stage_self_update":
                return self.updater.stage(args.get("manifest_url",""))
            if name == "start_planned_task":
                runner = getattr(self, "planned_runner", None)
                return runner(args.get("title", "JARVIS Görevi"), args.get("goal", "")) if runner else "Görev planlayıcı hazır değil."
            if name == "browser_search":
                return self.browser.search(args.get("query", ""))
            if name == "browser_visit":
                return self.browser.visit(args.get("url", ""))
            if name == "browser_click":
                return self.browser.click(args.get("url", ""), args.get("text", ""), args.get("selector", ""))
            if name == "clipboard_copy":
                return self._clipboard_copy(args.get("text", ""))
            if name == "clipboard_read":
                return self._clipboard_read()
            if name == "copy_selected_text":
                return self._copy_selected_text()
            if name == "paste_clipboard":
                return self._paste_clipboard(bool(args.get("press_enter", False)))
            if name == "paste_text":
                return self._paste_text(args.get("text", ""), bool(args.get("press_enter", False)))
            # ---- v2.8.2: ekran ve bilgisayar kontrolü
            if name in ("look_at_screen", "computer_task", "stop_computer_task", "list_windows",
                        "focus_window", "keyboard_type", "keyboard_press", "mouse_click", "save_screenshot"):
                from core import computer as C
                if name == "look_at_screen":
                    return C.look_at_screen(args.get("question", ""))
                if name == "computer_task":
                    if not hasattr(self, "computer_agent"):
                        self.computer_agent = C.ComputerAgent()
                    return self.computer_agent.start(args.get("goal", ""))
                if name == "stop_computer_task":
                    agent = getattr(self, "computer_agent", None)
                    if agent and agent.busy:
                        agent.stop_flag = True
                        return "Bilgisayar görevi durduruluyor."
                    return "Çalışan bilgisayar görevi yok."
                if name == "list_windows":
                    return "Açık pencereler:\n" + "\n".join("- " + t for t in C.list_windows()[:40])
                if name == "focus_window":
                    return C.focus_window(args.get("title", ""))
                if name == "keyboard_type":
                    return C.type_text(args.get("text", ""))
                if name == "keyboard_press":
                    return C.press_keys(args.get("keys", ""))
                if name == "mouse_click":
                    kind = {"right": "right_click", "double": "double_click"}.get(args.get("button"), "click")
                    return C.mouse(kind, args.get("x"), args.get("y"))
                if name == "save_screenshot":
                    return C.save_screenshot()
            return "Bilinmeyen araç."
        except Exception as exc:
            return f"TOOL_ERROR: {exc}"

    @staticmethod
    def _clipboard_copy(text):
        text = str(text or "")
        if not text:
            return "Kopyalanacak metin boş."
        try:
            import pyperclip
            pyperclip.copy(text)
            return f"Pano güncellendi: {len(text)} karakter kopyalandı."
        except Exception as exc:
            return f"TOOL_ERROR: Pano yazılamadı: {exc}"

    @staticmethod
    def _clipboard_read():
        try:
            import pyperclip
            value = pyperclip.paste() or ""
            return value if value else "Pano boş."
        except Exception as exc:
            return f"TOOL_ERROR: Pano okunamadı: {exc}"

    @staticmethod
    def _keyboard():
        try:
            import pyautogui
            pyautogui.PAUSE = 0.04
            return pyautogui
        except Exception as exc:
            raise RuntimeError("Klavyeyi kontrol etmek için pyautogui gerekli. INSTALL.bat'ı çalıştır.") from exc

    def _copy_selected_text(self):
        # Kullanıcının mevcut panosunu kaybetmemek için önce sakla, seçimi kopyala,
        # metni oku; ardından eski panoyu geri yükle.
        try:
            import pyperclip
            old_clipboard = pyperclip.paste() or ""
            pyautogui = self._keyboard()
            pyautogui.hotkey("ctrl", "c")
            import time
            time.sleep(0.12)
            copied = pyperclip.paste() or ""
            try:
                pyperclip.copy(old_clipboard)
            except Exception:
                pass
            return copied if copied else "Seçili metin bulunamadı veya kopyalanamadı."
        except Exception as exc:
            return f"TOOL_ERROR: Seçili metin kopyalanamadı: {exc}"

    def _paste_clipboard(self, press_enter=False):
        try:
            pyautogui = self._keyboard()
            pyautogui.hotkey("ctrl", "v")
            if press_enter:
                pyautogui.press("enter")
            return "Pano içeriği yapıştırıldı." + (" Enter'a basıldı." if press_enter else "")
        except Exception as exc:
            return f"TOOL_ERROR: Yapıştırılamadı: {exc}"

    def _paste_text(self, text, press_enter=False):
        result = self._clipboard_copy(text)
        if result.startswith("TOOL_ERROR"):
            return result
        return self._paste_clipboard(press_enter)

    @staticmethod
    def _clipboard_available():
        try:
            import pyperclip  # noqa: F401
            import pyautogui  # noqa: F401
            return True
        except Exception:
            return False

    def _find_executable(self, exe):
        found = shutil.which(exe)
        if found:
            return found
        for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if not base:
                continue
            try:
                hits = list(Path(base).rglob(exe))
                if hits:
                    return str(hits[0])
            except Exception:
                pass
        return None

    def _open_application(self, app):
        exe = APP_ALIASES.get(app.strip().lower())
        if exe:
            if exe == "explorer.exe":
                subprocess.Popen(["explorer.exe"])
                return "Dosya Gezgini açıldı."
            path = shutil.which(exe)          # hızlı yol; yoksa Başlat Menüsü dizinine düş
            if path:
                subprocess.Popen([path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return f"{app} açıldı."
        # v2.9: Başlat Menüsü'ndeki her uygulama (core/apps.py)
        if not getattr(__import__('config'), "APP_DISCOVERY", True):
            if exe:
                path = self._find_executable(exe)
                if path:
                    subprocess.Popen([path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return f"{app} açıldı."
            return "Bu uygulamaya izin verilmiyor."
        from core import apps
        return apps.open_app(app)

    def _close_application(self, app):
        exe = APP_ALIASES.get(app.strip().lower())
        if not exe:
            if not getattr(__import__('config'), "APP_DISCOVERY", True):
                return "Bu uygulama izin verilen listede değil."
            from core import apps
            return apps.close_app(app)
        result = subprocess.run(
            ["taskkill", "/IM", exe, "/T", "/F"],
            capture_output=True, text=True, shell=False
        )
        return f"{app} kapatıldı." if result.returncode == 0 else f"{app} çalışmıyor veya kapatılamadı."

    def _standard_folder(self, name):
        from core.files import known_folder          # v3.5: OneDrive'a taşınmış klasörün gerçek yeri
        mapping = {
            "masaüstü": "Desktop", "desktop": "Desktop", "belgeler": "Documents", "documents": "Documents",
            "indirilenler": "Downloads", "downloads": "Downloads",
        }
        key = mapping.get(name.strip().lower())
        return known_folder(key) if key else None

    def _open_folder(self, folder):
        path = self._standard_folder(folder)
        if not path:
            return "Yalnızca Masaüstü, Belgeler ve İndirilenler açılabilir."
        if not path.exists():
            return f"Klasör bulunamadı: {path}"
        os.startfile(str(path))
        return f"{folder} klasörü açıldı."

    def _safe_path(self, text):
        from core import files
        raw = Path(os.path.expandvars(os.path.expanduser(text.strip())))
        return files.allowed(raw if raw.is_absolute() else Path.cwd() / raw)

    def _open_file(self, path_text):
        from core import files
        path, error = files.resolve(path_text)       # v3.5: tam yol ya da yalnızca dosya adı
        if error:
            return error
        os.startfile(str(path))
        return f"{path.name} açıldı."

    def _open_url(self, url):
        url = url.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            return "Yalnızca http/https adresleri açılabilir."
        webbrowser.open(url)
        return "Adres tarayıcıda açıldı."

    def _system_info(self):
        import platform, psutil
        disk = psutil.disk_usage(Path.home().anchor)
        temp = self._cpu_temperature()
        return (f"Windows: {platform.platform()}\n"
                f"CPU kullanımı: {psutil.cpu_percent(interval=0.15):.0f}%\n"
                f"RAM kullanımı: {psutil.virtual_memory().percent:.0f}%\n"
                f"CPU sıcaklığı: {temp if temp is not None else '--'}°C\n"
                f"Disk kullanımı: {disk.percent:.0f}%")

    def _cpu_temperature(self):
        try:
            import psutil
            temps = psutil.sensors_temperatures(fahrenheit=False)
            vals = [float(e.current) for entries in temps.values() for e in entries
                    if e.current is not None and 0 < float(e.current) < 110]
            if vals: return max(vals)
        except Exception: pass
        try:
            import wmi
            c = wmi.WMI(namespace=r"root\OpenHardwareMonitor")
            vals = [float(x.Value) for x in c.Sensor()
                    if getattr(x, "SensorType", "") == "Temperature" and 0 < float(x.Value) < 110]
            if vals: return max(vals)
        except Exception: pass
        return None

    def _jarvis_status(self):
        import os, config, requests
        try:
            base = str(getattr(config, "OLLAMA_URL", "")).split("/api")[0]
            requests.get(base, timeout=1.5).raise_for_status()
            ollama = True
        except Exception:
            ollama = False
        manifest = str(getattr(config, "UPDATE_MANIFEST_URL", "") or "").strip() or \
            self.updater.github_manifest_url(getattr(config, "GITHUB_REPO", ""))
        council = bool(getattr(self, "council_runner", None))
        providers = {
            "ollama": ollama,
            "openai": bool(os.getenv("OPENAI_API_KEY")),
            "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
            "gemini": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
        }
        return {
            "background_tasks": bool(getattr(self, "background_runner", None)),
            "persistent_task_history": data_path("background_tasks.json").exists(),
            "ai_council": council,
            "council_providers": providers,
            "ollama": ollama,
            "openai_key": providers["openai"],
            "anthropic_key": providers["anthropic"],
            "gemini_key": providers["gemini"],
            "safe_staged_updater": hasattr(self, "updater"),
            "auto_update_configured": bool(getattr(config, "AUTO_UPDATE_CHECK", False) and manifest),
            "update_manifest_configured": bool(manifest),
            "auto_update_on_start": bool(getattr(config, "AUTO_APPLY_UPDATES_ON_START", False)),
            "voice_profiles": ["V1", "V2", "V3"],
            "web_search": bool(getattr(self.web, "available", False)),
            "browser_automation": bool(getattr(self.browser, "available", False)),
            "clipboard_tools": bool(getattr(__import__('config'), "CLIPBOARD_ENABLED", True) and self._clipboard_available()),
            "memory": self.memory is not None,
            "planner": bool(getattr(self, "planned_runner", None)),
            "suno": False,
            "phone_server": bool(getattr(config, "PHONE_SERVER_ENABLED", True)),
            "github_repo": str(getattr(config, "GITHUB_REPO", "") or ""),
            "version": self.updater.current_version(),
        }
