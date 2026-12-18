"""JARVIS v2.9 — kurulu uygulamaları bulma, açma ve kapatma.

v2.8'de yalnızca elle yazılmış 15 uygulama açılabiliyordu ("Bambu Studio izinli değil").
Artık Başlat Menüsü'ndeki her uygulama adıyla açılır:

  1. `Get-StartApps` (PowerShell): klasik + Microsoft Store uygulamaları, AppID ile.
     Açma: explorer.exe shell:AppsFolder\\<AppID>  — Başlat'tan tıklamakla aynı.
  2. Yedek: Başlat Menüsü ve Masaüstü klasörlerindeki .lnk / .url kısayolları.

Liste data/app_index.json'a kaydedilir (1 gün geçerli; bulunamazsa bir kez yenilenir).
Kapatma: önce nazikçe (taskkill /PID, zorlamasız) — uygulama "kaydedilsin mi?" diye
sorabilir. Zorla öldürmez; kaydedilmemiş iş kaybolmasın. Sistem süreçlerine ve
JARVIS'in kendisine dokunmaz.
"""
import difflib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from core.paths import data_path
from core.turkish import fold

CACHE_TTL = 24 * 3600
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_SKIP = re.compile(r"uninstall|kaldır|kaldir|readme|beni oku|help|yardım|documentation|"
                   r"website|web site|manual|release notes|license|lisans|changelog", re.I)
_FILLER = {"uygulamasi", "uygulamasini", "uygulama", "uygulamayi", "programi", "programini",
           "program", "app", "oyunu", "oyununu", "lutfen", "jarvis"}
PROTECTED = {"explorer", "python", "pythonw", "py", "pyw", "svchost", "csrss", "wininit", "winlogon",
             "lsass", "services", "smss", "dwm", "system", "registry", "fontdrvhost", "sihost",
             "taskhostw", "ctfmon", "conhost", "runtimebroker", "searchhost", "startmenuexperiencehost",
             "ollama", "ollama app"}


# ------------------------------------------------------------------ metin
def norm(text):
    """'Bambu Studio'yu' -> 'bambu studio'; Türkçe harfler sadeleşir, dolgu kelimeler atılır."""
    t = fold(text)
    t = re.sub(r"['’`][a-zçğıöşü]*", " ", t)                  # kesme işaretli ekler
    t = (t.replace("ç", "c").replace("ğ", "g").replace("ö", "o")
         .replace("ş", "s").replace("ü", "u"))
    t = re.sub(r"\.(exe|lnk|url)\b", " ", t)
    t = re.sub(r"[^a-z0-9+#]+", " ", t)
    return " ".join(w for w in t.split() if w not in _FILLER)


# Sesle söylenişler -> Başlat Menüsü'ndeki ad
NICKNAMES = {"krom": "google chrome", "gugil krom": "google chrome", "chrome": "google chrome",
             "vs code": "visual studio code", "vscode": "visual studio code", "vs kod": "visual studio code",
             "edge": "microsoft edge", "ec": "microsoft edge", "word": "word", "excel": "excel",
             "ayar": "ayarlar", "settings": "ayarlar", "calculator": "hesap makinesi",
             "notepad": "not defteri"}


def _score(query, name):
    """0..1 arası benzerlik; 0 = eşleşme yok."""
    if len(query or "") < 2 or not name:
        return 0.0
    if query == name:
        return 1.0
    q, n = query.split(), name.split()
    # tüm sorgu kelimeleri, addaki kelimelerin başında geçiyor: "bambu" -> "bambu studio"
    if all(any(w.startswith(x) for w in n) for x in q):
        return 0.9 - 0.01 * max(0, len(n) - len(q))
    # addaki tüm kelimeler sorguda: "spotify muzik" -> "spotify"
    if all(any(x.startswith(w) for x in q) for w in n):
        return 0.8 - 0.01 * max(0, len(q) - len(n))
    ratio = difflib.SequenceMatcher(None, query, name).ratio()
    return ratio if ratio >= 0.78 else 0.0


# ---------------------------------------------------------------- tarama
def _ps_start_apps():
    cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
           "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                       capture_output=True, timeout=25, creationflags=_NO_WINDOW)
    raw = (r.stdout or b"").decode("utf-8", "replace").strip()
    if not raw:
        return []
    data = json.loads(raw)
    if isinstance(data, dict):
        data = [data]
    return [{"name": d.get("Name", ""), "appid": d.get("AppID", "")} for d in data
            if d.get("Name") and d.get("AppID")]


def _shortcut_dirs():
    env = os.environ
    dirs = [Path(env.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            Path(env.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            Path.home() / "Desktop", Path(env.get("PUBLIC", "")) / "Desktop"]
    return [d for d in dirs if str(d) not in ("", ".") and d.exists()]


def _scan_shortcuts():
    out = []
    for base in _shortcut_dirs():
        for pattern in ("*.lnk", "*.url", "*.appref-ms"):
            try:
                for p in base.rglob(pattern):
                    out.append({"name": p.stem, "path": str(p)})
            except OSError:
                pass
    return out


def scan():
    entries = []
    try:
        entries.extend(_ps_start_apps())
    except Exception as exc:
        print("[UYGULAMA] Get-StartApps okunamadı:", exc)
    seen = {norm(e["name"]) for e in entries}
    for e in _scan_shortcuts():
        key = norm(e["name"])
        if key and key not in seen:
            seen.add(key)
            entries.append(e)
    return [e for e in entries if not _SKIP.search(e["name"])]


# ------------------------------------------------------------------ dizin
class AppIndex:
    def __init__(self, path=None, scanner=scan, now=time.time):
        self.path = Path(path) if path else data_path("app_index.json")
        self.scanner = scanner
        self.now = now
        self.entries = None
        self.at = 0.0

    def _load(self):
        if self.entries is not None and self.now() - self.at < CACHE_TTL:
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if self.now() - float(data.get("at", 0)) < CACHE_TTL and data.get("entries"):
                self.entries, self.at = data["entries"], float(data["at"])
                return
        except Exception:
            pass
        self.refresh()

    def refresh(self):
        self.entries = self.scanner()
        self.at = self.now()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"at": self.at, "entries": self.entries}, ensure_ascii=False),
                                 encoding="utf-8")
        except OSError:
            pass
        return len(self.entries)

    def ranked(self, query):
        self._load()
        q = norm(query)
        q = NICKNAMES.get(q, q)
        scored = [(_score(q, norm(e["name"])), e) for e in self.entries or []]
        scored = [x for x in scored if x[0] > 0]
        scored.sort(key=lambda x: (-x[0], len(x[1]["name"])))
        return scored

    def find(self, query, retry=True):
        hits = self.ranked(query)
        if not hits and retry:                       # yeni kurulmuş olabilir
            self.refresh()
            hits = self.ranked(query)
        return hits[0][1] if hits else None

    def suggest(self, query, n=4):
        self._load()
        q = norm(query)
        names = {norm(e["name"]): e["name"] for e in self.entries or []}
        close = difflib.get_close_matches(q, list(names), n=n, cutoff=0.5)
        return [names[c] for c in close]


_index = None


def index():
    global _index
    if _index is None:
        _index = AppIndex()
    return _index


# ------------------------------------------------------------ aç / kapat
def launch(entry):
    if entry.get("appid"):
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + entry["appid"]],
                         creationflags=_NO_WINDOW)
    else:
        os.startfile(entry["path"])
    return f"{entry['name']} açıldı."


def open_app(query):
    entry = index().find(query)
    if entry:
        return launch(entry)
    sugg = index().suggest(query)
    if sugg:
        return f"'{query}' adında bir uygulama bulamadım. Şunlardan biri mi: " + ", ".join(sugg) + "?"
    return f"'{query}' bilgisayarda kurulu görünmüyor."


def _exe_hint(entry):
    """AppID ya da kısayol yolundan .exe adı (varsa)."""
    for key in ("appid", "path"):
        v = str(entry.get(key) or "")
        if v.lower().endswith(".exe"):
            return Path(v.replace("\\", "/")).stem
    return ""


def _protected_pids():
    pids = {os.getpid()}
    try:
        import psutil
        pids.update(p.pid for p in psutil.Process(os.getpid()).parents())
    except Exception:
        pass
    return pids


def matching_processes(query, procs=None):
    """Sorguya uyan çalışan süreçler: [(pid, ad)]."""
    import psutil
    q = norm(query)
    entry = index().find(query, retry=False)
    targets = {q}
    if entry:
        targets.add(norm(entry["name"]))
        hint = _exe_hint(entry)
        if hint:
            targets.add(norm(hint))
    skip = _protected_pids()
    out = []
    for p in procs if procs is not None else psutil.process_iter(["pid", "name"]):
        name = (p.info.get("name") or "") if hasattr(p, "info") else p.name()
        stem = norm(Path(name).stem.replace("-", " ").replace("_", " "))
        if not stem or stem in PROTECTED or Path(name).stem.lower() in PROTECTED:
            continue
        pid = p.info["pid"] if hasattr(p, "info") else p.pid
        if pid in skip:
            continue
        if any(t and (stem == t or _score(t, stem) >= 0.85 or _score(stem, t) >= 0.85) for t in targets):
            out.append((pid, name))
    return out


def close_app(query, wait=3.0):
    procs = matching_processes(query)
    if not procs:
        return f"'{query}' şu an çalışmıyor."
    for pid, _ in procs:
        subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True, creationflags=_NO_WINDOW)
    import psutil
    deadline = time.time() + wait
    alive = [pid for pid, _ in procs]
    while alive and time.time() < deadline:
        time.sleep(0.25)
        alive = [pid for pid in alive if psutil.pid_exists(pid)]
    name = procs[0][1]
    if alive:
        return (f"{name} kapanma isteği gönderildi ama hâlâ açık; kaydedilmemiş bir iş "
                f"olabilir, ekrandaki soruyu cevaplayın efendim.")
    return f"{name} kapatıldı."
