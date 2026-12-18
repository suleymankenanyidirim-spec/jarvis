"""JARVIS v2.8.4 — sade ekrana geri dönen bilgi panelleri.

v2.7'de ekrandan kaldırılan hava durumu ve sensör panelleri artık:
  • ÜST ŞERİT (hep açık, I tuşu ile gizle/göster): solda saat + tarih, sağda canlı hava ikonu + sıcaklık.
  • HAVA PANELİ ("hava nasıl?", "yarın yağmur var mı?" ya da W): büyük animasyonlu hava ikonu, hissedilen
    sıcaklık, nem, rüzgâr ve 3 günlük tahmin. JARVIS cevabı beyni beklemeden sesli söyler.
  • SİSTEM PANELİ ("sistem durumu", "bilgisayar nasıl?" ya da S): işlemci / bellek / ekran kartı / sıcaklık
    göstergeleri, son 1 dakikanın grafikleri, disk ve arka plan görevleri.
Paneller kamera paneli gibi animasyonla açılır, 14 sn sonra (ya da ESC ile) kapanır.
"""
import math
import re
import threading
import time
from collections import deque
from datetime import datetime

import numpy as np
import requests

import config

TAU = math.tau
W, H = 1280, 720
CYAN = np.array((0.04, 0.78, 1.0), "f4")
ICE = np.array((0.55, 0.93, 1.0), "f4")
SUN = np.array((1.0, 0.72, 0.22), "f4")
CLOUD = np.array((0.80, 0.92, 1.0), "f4")
RED = np.array((1.0, 0.35, 0.30), "f4")
TXT = (0.70, 0.90, 0.96)

DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
          "Ekim", "Kasım", "Aralık")
from core.weather import KIND_TR, weather_kind  # v3.2: ortak hava modülü (core/weather.py)

_WEATHER_RE = re.compile(r"\bhava(\s*durumu)?\b|\byağmur|\byagmur|\bkar\s+yağ|\bsıcaklık|\bkaç\s+derece|"
                         r"\bşemsiye|\bsemsiye|\brüzgar|\brüzgâr", re.I)
_SYSTEM_RE = re.compile(r"sistem\s*(durum|nasıl|rapor)|bilgisayar(ın|im|ım)?\s*(durum|nasıl)|"
                        r"\b(işlemci|cpu|ram|bellek|ekran kartı|gpu)\b.*(kaç|durum|ne|nasıl)|performans", re.I)


def is_weather_query(text):
    return bool(_WEATHER_RE.search(str(text or "")))


def is_system_query(text):
    return bool(_SYSTEM_RE.search(str(text or "")))


def weather_sentence(wx, city):
    if not wx:
        return None
    cur = wx["current"]
    s = (f"Şu an {city} için {cur['temp']:.0f} derece, hava {KIND_TR.get(cur['kind'], 'bulutlu')} efendim.")
    if wx.get("daily"):
        d0 = wx["daily"][0]
        s += f" Bugün en yüksek {d0['max']:.0f}, en düşük {d0['min']:.0f} derece."
        if len(wx["daily"]) > 1:
            d1 = wx["daily"][1]
            s += f" Yarın {KIND_TR.get(d1['kind'], 'bulutlu')}, {d1['max']:.0f} dereceye kadar çıkacak."
        if any(d["kind"] in ("rain", "storm") for d in wx["daily"][:2]):
            s += " Şemsiyenizi unutmayın."
    return s


def system_sentence(cur):
    parts = []
    if cur.get("cpu") is not None:
        parts.append(f"işlemci yüzde {cur['cpu']:.0f}")
    if cur.get("ram") is not None:
        parts.append(f"bellek yüzde {cur['ram']:.0f}")
    if cur.get("gpu") is not None:
        parts.append(f"ekran kartı yüzde {cur['gpu']:.0f}")
    if cur.get("temp") is not None:
        parts.append(f"sıcaklık {cur['temp']:.0f} derece")
    if not parts:
        return "Sensörler henüz okunuyor efendim."
    hot = [k for k in ("cpu", "ram", "gpu") if (cur.get(k) or 0) > 85] or \
        (["temp"] if (cur.get("temp") or 0) > 85 else [])
    tail = " Biraz zorlanıyoruz efendim." if hot else " Her şey yolunda efendim."
    return "Sistem durumu: " + ", ".join(parts) + "." + tail


def _rgba(rgb, a):
    return (float(rgb[0]), float(rgb[1]), float(rgb[2]), float(a))


def _cfg(name, default):
    return getattr(config, name, default)


class InfoHUDMixin:
    INFO_S = 14.0
    HIST = 60

    def _init_info_hud(self):
        self.wx = None                     # {"current": {...}, "daily": [...]} — open-meteo
        self.wx_error = None
        self.show_header = bool(_cfg("HUD_HEADER", True))
        self.info_panel = None             # ("hava"|"sistem", başlangıç, bitiş)
        self.hist = {k: deque(maxlen=self.HIST) for k in ("cpu", "ram", "gpu", "temp")}
        self._hist_t = 0.0

    def start_info_threads(self):
        threading.Thread(target=self._weather_loop, daemon=True).start()

    # -------------------------------------------------------------- veri
    def fetch_weather(self):
        from core.weather import fetch
        return fetch(_cfg("LOCATION_LAT", 41.0082), _cfg("LOCATION_LON", 28.9784), 4)

    def _weather_loop(self):
        while self.running:
            try:
                self.wx = self.fetch_weather()
                self.wx_error = None
            except Exception as exc:
                self.wx_error = str(exc)[:80]
            for _ in range(600):           # 10 dk
                if not self.running:
                    return
                time.sleep(1)

    def _sample_hist(self, now):
        if now - self._hist_t >= 1.0:
            self._hist_t = now
            for k in self.hist:
                v = self.cur.get(k)
                self.hist[k].append(float(v) if v is not None else 0.0)

    # ----------------------------------------------------------- komutlar
    def open_info_panel(self, kind, seconds=None):
        now = time.time()
        start = now if not (self.info_panel and self.info_panel[0] == kind and now < self.info_panel[2]) \
            else self.info_panel[1]
        self.info_panel = (kind, start, now + float(seconds or self.INFO_S))

    def close_info_panel(self):
        if self.info_panel:
            k, s, e = self.info_panel
            self.info_panel = (k, s, min(e, time.time() + 0.4))

    def info_active(self, now):
        return bool(self.info_panel) and now < self.info_panel[2]

    def handle_info_command(self, text, force=False):
        """Hava/sistem sorularını beyni beklemeden cevaplar. Cevapladıysa True.

        v3.2: görsel kartlar açıkken sesli/yazılı hava soruları beyne gider (her şehir + hava kartı);
        bu panel yalnızca W tuşuyla (force=True) ya da kartlar kapalıyken açılır.
        """
        cards_on = bool(_cfg("VISUAL_CARDS", True) and _cfg("VISUAL_WEATHER", True))
        if is_weather_query(text) and (force or not cards_on):
            self.open_info_panel("hava")
            line = weather_sentence(self.wx, _cfg("LOCATION_NAME", "İstanbul").split(",")[0].title())
            if line is None:
                if self.wx is None:
                    threading.Thread(target=self._refresh_and_say_weather, daemon=True).start()
                    return True
                return False
            self.show_subtitle(line)
            self.speaker.speak(line)
            return True
        if is_system_query(text):
            self.open_info_panel("sistem")
            line = system_sentence(self.cur)
            self.show_subtitle(line)
            self.speaker.speak(line)
            return True
        return False

    def _refresh_and_say_weather(self):
        try:
            self.wx = self.fetch_weather()
        except Exception as exc:
            self.wx_error = str(exc)[:80]
        line = weather_sentence(self.wx, _cfg("LOCATION_NAME", "İstanbul").split(",")[0].title()) or \
            "Hava durumu servisine ulaşamadım efendim."
        from core import events
        events.publish("SAY", line)

    # -------------------------------------------------------------- çizim
    def disc(self, cx, cy, r, color):
        self.arcs(cx, cy, 0.0, r, [0.0], TAU, color, seg=max(12, int(r)))

    def weather_icon(self, kind, cx, cy, s=1.0, a=1.0, t=0.0):
        """Animasyonlu hava ikonu; s = ölçek (1 = küçük şerit boyutu)."""
        sun = _rgba(SUN, 0.95 * a)
        col = _rgba(CLOUD, 0.85 * a)

        def cloud(dx, dy, k=1.0):
            x = cx + dx + math.sin(t * 0.6) * 2 * s
            y = cy + dy
            self.disc(x - 7 * s * k, y + 3 * s * k, 5 * s * k, col)
            self.disc(x, y - 2 * s * k, 7.5 * s * k, col)
            self.disc(x + 8 * s * k, y + 2 * s * k, 5.5 * s * k, col)
            self.rect(x - 8 * s * k, y + 2 * s * k, 17 * s * k, 6 * s * k, col)

        def sunburst(x, y, r):
            self.disc(x, y, r, sun)
            ang = np.arange(10) * TAU / 10 + t * 0.4
            r0, r1 = r * 1.35, r * (1.8 + 0.15 * math.sin(t * 3))
            self.lines(np.stack([x + np.cos(ang) * r0, y + np.sin(ang) * r0,
                                 x + np.cos(ang) * r1, y + np.sin(ang) * r1], 1), 1.6 * s ** 0.5, sun)
            self.glow(x, y, r * 3.2, _rgba(SUN, 0.25 * a), 2.0)

        if kind == "clear":
            sunburst(cx, cy, 7 * s)
        elif kind == "partly":
            sunburst(cx + 6 * s, cy - 6 * s, 6 * s)
            cloud(-1 * s, 2 * s)
        elif kind == "fog":
            for i in range(3):
                off = math.sin(t * 0.8 + i) * 3 * s
                self.lines([(cx - 12 * s + off, cy + (-6 + i * 6) * s, cx + 12 * s + off, cy + (-6 + i * 6) * s)],
                           2.0 * s ** 0.5, col)
        else:
            cloud(0, -4 * s)
            if kind in ("rain", "storm"):
                segs = []
                for i in range(4):
                    ph = (t * 1.6 + i * 0.27) % 1.0
                    x0 = cx + (-9 + i * 6) * s
                    y0 = cy + (7 + ph * 10) * s
                    segs.append((x0, y0, x0 - 2 * s, y0 + 5 * s))
                self.lines(segs, 1.6 * s ** 0.5, _rgba(CYAN, a))
            if kind == "snow":
                for i in range(4):
                    ph = (t * 0.5 + i * 0.25) % 1.0
                    self.disc(cx + (-9 + i * 6) * s + math.sin(t * 2 + i) * 2 * s, cy + (8 + ph * 10) * s,
                              1.6 * s ** 0.6, col)
            if kind == "storm" and (t % 2.2) < 0.18:
                self.polyline([(cx + 1 * s, cy + 6 * s), (cx - 3 * s, cy + 12 * s), (cx + 2 * s, cy + 12 * s),
                               (cx - 2 * s, cy + 18 * s)], 2.2 * s ** 0.5, _rgba(SUN, a))
                self.glow(cx, cy + 12 * s, 20 * s, _rgba(SUN, 0.4 * a), 2.0)

    def draw_header(self, now):
        """Üst şerit: saat/tarih ve canlı hava (yazılar keskin katmanda)."""
        if not self.show_header:
            return
        d = datetime.now()
        self.text(d.strftime("%H:%M"), 34, 22, 26, (0.90, 0.98, 1.0), 0.80, spacing=2)
        self.text(f"{d.day} {MONTHS[d.month - 1]} {DAYS[d.weekday()]}".upper(), 36, 58, 10, TXT, 0.45,
                  spacing=3)
        city = _cfg("LOCATION_NAME", "İSTANBUL, TR").split(",")[0].upper()
        if self.wx:
            cur = self.wx["current"]
            self.weather_icon(cur["kind"], W - 150, 40, 1.0, 0.9, now)
            self.text(f"{cur['temp']:.0f}°", W - 120, 22, 26, (0.90, 0.98, 1.0), 0.80)
            self.text(city, W - 36, 58, 10, TXT, 0.45, align="r", spacing=3)
        else:
            self.text(city + "  ·  HAVA …", W - 36, 40, 10, TXT, 0.35, align="r", spacing=3)

    def draw_info_panel(self, now):
        if not self.info_active(now):
            return
        kind, start, end = self.info_panel
        a = min(1.0, (now - start) / 0.5, max(0.0, (end - now) / 0.4))
        a = 1 - (1 - a) ** 3
        x, y, w, h = 250.0, 110.0, 780.0, 470.0
        grow = 0.92 + 0.08 * a
        cx, cy = x + w / 2, y + h / 2
        x, y, w, h = cx - w * grow / 2, cy - h * grow / 2, w * grow, h * grow
        self._set_add(False)
        self.rect(x, y, w, h, (0.0, 0.015, 0.03, 0.88 * a))
        self._set_add(True)
        self._brackets(x - 6, y - 6, w + 12, h + 12, _rgba(CYAN, 0.8 * a), 30, 2.0)
        self.lines([(x, y + 54, x + w, y + 54)], 1.0, _rgba(CYAN, 0.3 * a))
        sweep = x + ((now - start) * 0.5 % 1.0) * w
        self.lines([(sweep, y, sweep, y + h)], 1.0, _rgba(CYAN, 0.10 * a))
        if kind == "hava":
            self._draw_weather_panel(x, y, w, h, a, now)
        else:
            self._draw_system_panel(x, y, w, h, a, now)

    def _draw_weather_panel(self, x, y, w, h, a, now):
        city = _cfg("LOCATION_NAME", "İSTANBUL, TR").upper()
        self.text("HAVA DURUMU  ·  " + city, x + 28, y + 18, 13, TXT, 0.7 * a, spacing=4)
        if not self.wx:
            msg = "HAVA VERİSİ ALINIYOR…" if not self.wx_error else "HAVA SERVİSİNE ULAŞILAMADI"
            self.text(msg, x + w / 2, y + h / 2, 16, TXT, 0.8 * a, align="c", spacing=3)
            return
        cur = self.wx["current"]
        self.weather_icon(cur["kind"], x + 150, y + 190, 5.2, a, now)
        self.text(f"{cur['temp']:.0f}°", x + 300, y + 120, 72, (0.92, 0.99, 1.0), 0.95 * a)
        self.text(KIND_TR.get(cur["kind"], "").upper(), x + 304, y + 214, 15, TXT, 0.8 * a, spacing=4)
        rows = [("HİSSEDİLEN", f"{cur['feels']:.0f}°"), ("NEM", f"%{cur['hum']:.0f}"),
                ("RÜZGÂR", f"{cur['wind']:.0f} km/s")]
        for i, (k, v) in enumerate(rows):
            yy = y + 96 + i * 52
            self.text(k, x + w - 210, yy, 11, TXT, 0.5 * a, spacing=2)
            self.text(v, x + w - 40, yy + 16, 20, (0.9, 0.98, 1.0), 0.9 * a, align="r")
            self.rect(x + w - 210, yy + 44, 170, 1.5, _rgba(CYAN, 0.35 * a))
        # 3 günlük tahmin kartları
        days = self.wx["daily"][1:4]
        cw = (w - 56 - 24) / max(1, len(days))
        for i, d in enumerate(days):
            bx, by = x + 28 + i * (cw + 12), y + h - 150
            self.polyline([(bx, by), (bx + cw, by), (bx + cw, by + 122), (bx, by + 122)], 1.0,
                          _rgba(CYAN, 0.35 * a), closed=True)
            try:
                dn = DAYS[datetime.strptime(d["date"], "%Y-%m-%d").weekday()]
            except Exception:
                dn = d["date"]
            self.text(dn.upper(), bx + 14, by + 12, 11, TXT, 0.6 * a, spacing=2)
            self.weather_icon(d["kind"], bx + 42, by + 72, 1.8, a, now + i)
            self.text(f"{d['max']:.0f}° / {d['min']:.0f}°", bx + cw - 14, by + 56, 16,
                      (0.9, 0.98, 1.0), 0.9 * a, align="r")
            if d.get("rain") is not None:
                self.text(f"yağış %{d['rain']:.0f}", bx + cw - 14, by + 86, 11, TXT, 0.55 * a, align="r")

    def _gauge(self, cx, cy, r, value, color, a):
        self.ring(cx, cy, r, 4, _rgba(CYAN, 0.15 * a))
        v = max(0.0, min(1.0, value))
        if v > 0.004:
            col = RED if v > 0.9 else color
            self.arcs(cx, cy, r - 3, r + 3, [-math.pi / 2], TAU * v, _rgba(col, 0.95 * a))
            self.glow(cx + math.cos(-math.pi / 2 + TAU * v) * r, cy + math.sin(-math.pi / 2 + TAU * v) * r,
                      12, _rgba(col, 0.5 * a), 2.0)

    def _spark(self, key, x, y, w, h, color, a, vmax=100.0):
        vals = list(self.hist[key])
        self.lines([(x, y + h, x + w, y + h)], 1.0, _rgba(CYAN, 0.25 * a))
        if len(vals) < 2:
            return
        n = len(vals)
        xs = x + w - (n - 1 - np.arange(n)) * (w / (self.HIST - 1))
        ys = y + h - np.clip(np.array(vals, "f4") / vmax, 0, 1) * (h - 2)
        self.polyline(np.stack([xs, ys], 1), 1.6, _rgba(color, 0.9 * a))

    def _draw_system_panel(self, x, y, w, h, a, now):
        self.text("SİSTEM DURUMU", x + 28, y + 18, 13, TXT, 0.7 * a, spacing=4)
        items = [("cpu", "İŞLEMCİ", "%", 100.0), ("ram", "BELLEK", "%", 100.0), ("gpu", "EKRAN KARTI", "%", 100.0),
                 ("temp", "SICAKLIK", "°C", 100.0)]
        gw = (w - 56) / 4
        for i, (k, label, unit, vmax) in enumerate(items):
            v = self.cur.get(k)
            gx, gy = x + 28 + gw * i + gw / 2, y + 150
            self._gauge(gx, gy, 54, (v or 0) / vmax, CYAN if k != "temp" else SUN, a)
            self.text("--" if v is None else f"{v:.0f}{unit}", gx, gy - 14, 22, (0.92, 0.99, 1.0), 0.95 * a,
                      align="c")
            self.text(label, gx, gy + 70, 11, TXT, 0.6 * a, align="c", spacing=2)
            self._spark(k, gx - gw / 2 + 14, y + 260, gw - 28, 60, CYAN if k != "temp" else SUN, a)
        self.text("SON 1 DAKİKA", x + 28, y + 336, 10, TXT, 0.4 * a, spacing=3)
        # disk ve görevler
        try:
            import psutil
            du = psutil.disk_usage("C:\\")
            disk = f"C: {du.used / 2**30:.0f} / {du.total / 2**30:.0f} GB  (%{du.percent:.0f})"
        except Exception:
            disk = "C: --"
        self.text("DİSK", x + 28, y + 372, 11, TXT, 0.5 * a, spacing=2)
        self.text(disk, x + 28, y + 390, 15, (0.9, 0.98, 1.0), 0.9 * a)
        tasks = []
        try:
            tasks = [t for t in (self.brain.tasks.list() or []) if isinstance(t, dict)][-3:]
        except Exception:
            pass
        self.text("ARKA PLAN GÖREVLERİ", x + w / 2, y + 372, 11, TXT, 0.5 * a, spacing=2)
        if not tasks:
            self.text("çalışan görev yok", x + w / 2, y + 392, 13, TXT, 0.5 * a)
        for i, t in enumerate(tasks):
            st = {"running": "çalışıyor", "done": "bitti", "completed": "bitti", "failed": "hata",
                  "queued": "sırada", "pending": "sırada"}.get(str(t.get("status")), str(t.get("status", "?")))
            line = f"{str(t.get('title', 'görev'))[:34]}  ·  {st}"
            self.text(line, x + w / 2, y + 392 + i * 20, 13, (0.9, 0.98, 1.0), 0.8 * a)
