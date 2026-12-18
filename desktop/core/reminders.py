"""JARVIS v2.9 — zamanlayıcı ve hatırlatıcılar.

"10 dakika sonra çayı hatırlat", "saat 18:30'da toplantıyı hatırlat",
"yarın 09:00'da ilacımı hatırlat". Zamanı gelince HUD'a "SAY" olayı gider:
JARVIS altyazıyla yazar ve sesli söyler.

Hatırlatıcılar data/reminders.json'da durur; JARVIS kapalıyken zamanı geçenler
açılışta (12 saatten eskiyse sessizce atlanır) "kaçırılan hatırlatma" diye söylenir.
"""
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta

from core.paths import data_path

DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
          "Ekim", "Kasım", "Aralık")
MISSED_MAX = 12 * 3600


def now_text(dt=None):
    """'13 Aralık 2026 Pazar, 16:52' — beyne bağlam olarak gider."""
    if dt is None:
        from core.clock import now               # v3.5: her zaman Europe/Istanbul
        dt = now()
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year} {DAYS[dt.weekday()]}, {dt:%H:%M}"


def when_text(ts, now=None):
    dt, ref = datetime.fromtimestamp(ts), datetime.fromtimestamp(now or time.time())
    if dt.date() == ref.date():
        return f"bugün {dt:%H:%M}"
    if dt.date() == (ref + timedelta(days=1)).date():
        return f"yarın {dt:%H:%M}"
    return f"{dt.day} {MONTHS[dt.month - 1]} {DAYS[dt.weekday()]} {dt:%H:%M}"


def length_text(seconds):
    """90 -> '1 dakika 30 saniye'."""
    seconds = int(round(seconds))
    parts = [(seconds // 3600, "saat"), (seconds % 3600 // 60, "dakika"), (seconds % 60, "saniye")]
    return " ".join(f"{n} {name}" for n, name in parts if n) or "1 saniye"


_DAY_RE = re.compile(r"^(bugün|yarın)(?:\s+saat)?\s+(\d{1,2})(?:[:.](\d{2}))?$")


def parse_at(text, now=None):
    """'18:30' (geçtiyse yarın), 'yarın 9', '2026-12-14 09:00' ya da ISO → zaman damgası."""
    ref = datetime.fromtimestamp(now or time.time())
    m = _DAY_RE.match(str(text or "").strip().lower())
    if m and int(m[2]) < 24 and int(m[3] or 0) < 60:
        day = ref + timedelta(days=m[1] == "yarın")
        return day.replace(hour=int(m[2]), minute=int(m[3] or 0), second=0, microsecond=0).timestamp()
    raw = str(text or "").strip().replace("T", " ").replace(".", ":")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d:%m:%Y %H:%M"):
        try:
            return datetime.strptime(raw, fmt).timestamp()
        except ValueError:
            pass
    try:
        hm = datetime.strptime(raw, "%H:%M")
    except ValueError:
        raise ValueError(f"Saati anlayamadım: '{text}'. 'SS:DD' ya da 'YYYY-AA-GG SS:DD' olmalı.")
    dt = ref.replace(hour=hm.hour, minute=hm.minute, second=0, microsecond=0)
    if dt.timestamp() <= ref.timestamp():
        dt += timedelta(days=1)
    return dt.timestamp()


class ReminderService:
    def __init__(self, path=None, publish=None, now=time.time, notify=None):
        self.path = path or data_path("reminders.json")
        self.now = now
        self._publish = publish
        self.notify = notify            # v3.5: (başlık, metin) -> telefona görev bildirimi
        self._lock = threading.Lock()
        self.items = self._read()
        self._thread = None

    # ------------------------------------------------------------ dosya
    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [x for x in data if isinstance(x, dict) and "due" in x]
        except Exception:
            return []

    def _write(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            print("[HATIRLATICI] kaydedilemedi:", exc)

    # ------------------------------------------------------------ işlemler
    def add(self, message, minutes=None, at=None, kind="reminder"):
        message = str(message or "").strip() or ("" if kind == "timer" else "Zamanlayıcı doldu")
        now = self.now()
        if at:
            due = parse_at(at, now)
            if due <= now:
                raise ValueError("Bu saat geçmiş. Ne zaman hatırlatayım? Gelecekte bir zaman söyleyin.")
        elif minutes is not None:
            mins = float(minutes)
            if mins <= 0:
                raise ValueError("Süre sıfırdan büyük olmalı.")
            due = now + mins * 60
        else:
            raise ValueError("Ne zaman hatırlatayım? Dakika ya da saat söyleyin.")
        item = {"id": uuid.uuid4().hex[:6], "message": message, "due": due, "created": now}
        if kind == "timer":
            item.update(kind="timer", length=length_text(due - now))
        with self._lock:
            self.items.append(item)
            self.items.sort(key=lambda x: x["due"])
            self._write()
        return item

    def list(self):
        with self._lock:
            return list(self.items)

    def cancel(self, key):
        key = str(key or "").strip().lower()
        with self._lock:
            if key in ("all", "hepsi", "tümü", "tumu"):
                n = len(self.items)
                self.items = []
            else:
                keep = [x for x in self.items
                        if x["id"] != key and key not in x["message"].lower()]
                n = len(self.items) - len(keep)
                self.items = keep
            if n:
                self._write()
        return n

    def pop_due(self):
        now = self.now()
        with self._lock:
            due = [x for x in self.items if x["due"] <= now]
            if due:
                self.items = [x for x in self.items if x["due"] > now]
                self._write()
        return due

    def announce(self, item):
        late = self.now() - item["due"]
        if late > MISSED_MAX:
            return None
        if item.get("kind") == "timer":
            what = f"{item.get('length', '')} doldu" + (f": {item['message']}" if item["message"] else "")
            text = (f"Efendim, kapalıyken bir zamanlayıcı bitti ({when_text(item['due'], self.now())}): {what}."
                    if late > 120 else f"Efendim, {what}.")
        elif late > 120:
            text = f"Efendim, kaçırılan bir hatırlatma ({when_text(item['due'], self.now())}): {item['message']}"
        else:
            text = f"Efendim, hatırlatma: {item['message']}"
        publish = self._publish
        if publish is None:
            from core import events
            publish = events.publish
        publish("SAY", text)
        if self.notify:
            try:
                title = "Zamanlayıcı" if item.get("kind") == "timer" else "Hatırlatma"
                self.notify(f"{title}: {item['message'] or item.get('length', '')}", text)
            except Exception as exc:
                print("[HATIRLATICI] telefona iletilemedi:", exc)
        return text

    def tick(self):
        return [t for t in (self.announce(x) for x in self.pop_due()) if t]

    # ------------------------------------------------------------ döngü
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        def loop():
            while True:
                try:
                    self.tick()
                except Exception as exc:
                    print("[HATIRLATICI]", exc)
                time.sleep(1.0)
        self._thread = threading.Thread(target=loop, daemon=True, name="jarvis-reminders")
        self._thread.start()


_service = None


def service(notify=None):
    """Tek hizmet. `notify` ilk çağrıda verilir ki açılışta kaçırılanlar da telefona gitsin."""
    global _service
    if _service is None:
        _service = ReminderService()
    if notify is not None:
        _service.notify = notify
    _service.start()
    return _service
