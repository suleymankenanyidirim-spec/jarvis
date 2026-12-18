"""JARVIS v2.8 — HUD'un kamera modu, jest animasyonları ve zırh hologramı.

SadeHUD bu sınıfı miras alır; buradaki çizimler SadeHUD'un batch çizim
fonksiyonlarını (lines, dots, glow, text...) kullanır. Sahne geçişinde çizilen her
şey bloom'dan geçer, yani animasyonlar parlar.
"""
import math
import random
import re
import threading
import time

import moderngl
import numpy as np

import config

TAU = math.tau
W, H = 1280, 720
CYAN = np.array((0.04, 0.78, 1.0), "f4")
ICE = np.array((0.55, 0.93, 1.0), "f4")
HOT = np.array((1.0, 0.98, 0.93), "f4")
AMBER = np.array((1.0, 0.62, 0.15), "f4")
PINK = np.array((1.0, 0.22, 0.42), "f4")
GREEN = np.array((0.30, 1.0, 0.62), "f4")
TXT = (0.70, 0.90, 0.96)

HAND_BONES = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10),
              (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17),
              (17, 18), (18, 19), (19, 20))
TIPS = (4, 8, 12, 16, 20)

# Jest → (JARVIS'in kısa tepkisi, efekt rengi)
REACTIONS = {
    "kalp": ("Teşekkürler efendim, ben de sizi.", PINK),
    "kurt": ("Bozkurt selamı alındı efendim.", AMBER),
    "bas_parmak": ("Beğenmenize sevindim.", GREEN),
    "zafer": (None, ICE),
    "tamam": (None, GREEN),
    "rock": (None, AMBER),
    "kare": (None, CYAN),
}
SAD_LINES = ("İyi misiniz efendim? Konuşmak isterseniz buradayım.",
             "Biraz moraliniz bozuk görünüyor efendim. Size bir şarkı açmamı ister misiniz?")

_HOLO_RE = re.compile(r"\b(kask|zırh|zirh|suit|mark)\w*", re.I)
_STATUS_RE = re.compile(r"(durum|nasıl|nasil|ne alemde|kontrol|rapor|sağlık|saglik)", re.I)


def is_helmet_status_query(text):
    t = str(text or "")
    return bool(_HOLO_RE.search(t) and _STATUS_RE.search(t))


def _rgba(rgb, a):
    return (float(rgb[0]), float(rgb[1]), float(rgb[2]), float(a))


def _cfg(name, default):
    return getattr(config, name, default)


class CameraHUDMixin:
    PREVIEW_RECT = (320.0, 96.0, 640.0, 480.0)

    # ----------------------------------------------------------- kurulum
    def _init_camera_hud(self):
        from interface.hologram import Hologram
        self.camera = None
        self._img_tex = {}
        self.effects = []
        self.holo = Hologram()
        self.holo_until = 0.0
        self.holo_start = 0.0
        self.holo_status = ""
        self.cam_flash = None
        self._last_sad_talk = 0.0
        # Kamera paneli: "kamerayı aç" → animasyonla açılır, "kapat" diyene kadar açık kalır.
        self.cam_open = False
        self.cam_anim_t = 0.0          # son aç/kapa anı
        self.cam_wide = False          # geniş (tam ekran) kamera: vücut + 3B nesne
        self.wide_t = 0.0
        self.holo_obj = None
        # Açılış (boot) animasyonu ve referans görseller
        from interface.hologram import Still
        self.still_reactor = Still("ark_reaktor_hud.jpg", crop=(95, 30, 575, 270), height=300)
        self.still_helmet = Still("kask_tanilama_mk42.jpg", crop=(60, 150, 690, 560), height=260)
        self.boot_start = None

    # ------------------------------------------------------- kamera paneli
    CAM_OPEN_S = 0.7
    CAM_CLOSE_S = 0.45

    def open_camera_panel(self):
        if not self.cam_open:
            self.cam_open = True
            self.cam_anim_t = time.time()
        self.start_camera()

    def close_camera_panel(self):
        if self.cam_open:
            self.cam_open = False
            self.cam_anim_t = time.time()

    def toggle_camera_panel(self):
        (self.close_camera_panel if self.cam_open else self.open_camera_panel)()

    def camera_panel_progress(self, now):
        """0 = kapalı, 1 = tam açık. Kapanış bitince kamerayı durdurur."""
        el = now - self.cam_anim_t
        if self.cam_open:
            return min(1.0, el / self.CAM_OPEN_S)
        p = max(0.0, 1.0 - el / self.CAM_CLOSE_S)
        if p <= 0.0:
            self.cam_wide = False
            if self.camera is not None:
                self.stop_camera()
        return p

    def handle_camera_command(self, text):
        """'kamerayı aç / kapat' gibi komutları beyni beklemeden uygular. Uygulandıysa True."""
        t = str(text or "").lower().replace("İ", "i").replace("I", "ı")
        if not re.search(r"\bkamera", t):
            return False
        wide = bool(re.search(r"\b(geniş|genis|tam ekran|büyük)", t))
        if re.search(r"\b(kapat|kapa|kapan|sonlandır|durdur)", t):
            self.close_camera_panel()
            line = "Kamera kapatıldı efendim."
        elif re.search(r"\b(aç|ac|başlat|göster|goster)", t):
            if wide:
                self.open_wide_camera()
                line = "Geniş kamera açık efendim. Tüm vücudunuzu görüyorum; küpü elinizle yönetebilirsiniz."
            else:
                self.close_wide_camera()
                self.open_camera_panel()
                line = "Kamera açık efendim. Kapatmamı söyleyene kadar açık kalacak."
        else:
            return False
        self.show_subtitle(line)
        self.speaker.speak(line)
        return True

    # ------------------------------------------------------------ kamera
    def start_camera(self):
        if self.camera is not None and self.camera.running:
            return
        from vision.camera import CameraVision
        self.camera = CameraVision(camera_index=int(_cfg("CAMERA_INDEX", 0)),
                                   desktop_control=bool(_cfg("CAMERA_DESKTOP_CONTROL", True)))
        self._apply_wide_flags()
        self.camera.start()

    def stop_camera(self):
        if self.camera is not None:
            self.camera.stop()
        self.camera = None

    # ---------------------------------------------------------- hologram
    def show_hologram(self, status=None, seconds=None):
        self.holo.ensure_loaded()
        now = time.time()
        if now > self.holo_until:
            self.holo_start = now
        self.holo_until = now + float(seconds or _cfg("HOLOGRAM_SECONDS", 14))
        if status is not None:
            self.holo_status = str(status)

    def query_helmet_for_hologram(self):
        self.show_hologram("SORGULANIYOR…")

        def work():
            try:
                self.holo_status = self.brain.tools.helmet.durum()
            except Exception as exc:
                self.holo_status = f"hata ({exc})"
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ olaylar
    def handle_bus_events(self):
        from core import events
        for kind, value in events.drain():
            if kind == "GESTURE":
                self._on_gesture(value)
            elif kind == "CONTROL":
                self.cam_flash = ("MASAÜSTÜ KONTROLÜ AÇIK" if value else "MASAÜSTÜ KONTROLÜ KAPALI",
                                  time.time() + 2.0)
            elif kind == "EMOTION":
                self._on_emotion(value)
            elif kind == "HOLOGRAM":
                self.show_hologram(value)
            elif kind == "CAMERA":
                if value == "genis":
                    self.open_wide_camera()
                elif value == "ac":
                    self.close_wide_camera()
                    self.open_camera_panel()
                else:
                    self.close_camera_panel()
            elif kind == "LOGO":
                self.handle_logo_command(value)
            elif kind == "POSTURE":
                from vision.body import LABELS as BL
                self.cam_flash = ("VÜCUT: " + BL.get(value, value), time.time() + 1.6)
            elif kind == "COMPUTER":
                self.cam_flash = (str(value)[:70], time.time() + 3.0)
            elif kind == "COMPUTER_DONE":
                self.show_subtitle(str(value))
                self.speaker.speak(str(value)[:400])
            elif kind == "SAY":
                self.show_subtitle(str(value))
                self.speaker.speak(str(value))
            elif kind == "GREET":
                self.show_subtitle(value)
                self.speaker.speak(value)
            elif kind == "CAMERA_ERROR":
                self.show_subtitle("Kamera hatası: " + str(value), speak_sync=False)

    def _hand_center(self):
        snap = self.camera.snapshot() if self.camera else {}
        hands = snap.get("hands") or []
        px, py, pw, ph = self._preview_rect(snap)
        if not hands:
            return W / 2, H / 2
        xs = [x for hd in hands for x, _ in hd["norm"]]
        ys = [y for hd in hands for _, y in hd["norm"]]
        return px + pw * sum(xs) / len(xs), py + ph * sum(ys) / len(ys)

    def _on_gesture(self, g):
        from vision.gestures import LABELS
        if self.cam_wide and g == "tamam" and self.holo_obj is not None:
            self.holo_obj.next_shape()
        x, y = self._hand_center()
        self.effects.append({"kind": g, "t0": time.time(), "x": x, "y": y,
                             "seed": random.randint(0, 10 ** 6)})
        self.cam_flash = (LABELS.get(g, g.upper()), time.time() + 1.6)
        line = (REACTIONS.get(g) or (None, None))[0]
        if line and not getattr(self.speaker, "speaking", False):
            self.show_subtitle(line)
            self.speaker.speak(line)

    def _on_emotion(self, label):
        if label in ("aglama", "uzgun") and time.time() - self._last_sad_talk > 300:
            self._last_sad_talk = time.time()
            line = SAD_LINES[int(time.time()) % len(SAD_LINES)]
            if not getattr(self.speaker, "speaking", False):
                self.show_subtitle(line)
                self.speaker.speak(line)

    # -------------------------------------------------------- doku çizimi
    def _draw_image(self, name, rgb, x, y, w, h, alpha=1.0):
        """uint8 RGB/RGBA dizisini (üst satır ilk) mantıksal dikdörtgene çizer."""
        if rgb is None:
            return
        arr = rgb
        if arr.shape[2] == 3:
            arr = np.dstack([arr, np.full(arr.shape[:2], 255, "u1")])
        arr = np.ascontiguousarray(arr[::-1])          # GL dokuları alttan başlar
        hh, ww = arr.shape[:2]
        tex = self._img_tex.get(name)
        if tex is None or tex.size != (ww, hh):
            if tex is not None:
                tex.release()
            tex = self.ctx.texture((ww, hh), 4)
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            self._img_tex[name] = tex
        tex.write(arr.tobytes())
        self._flush()
        tex.use(0)
        self.text_prog["resolution"].value = (W, H)
        self.text_prog["tex"].value = 0
        self.text_prog["rect"].value = (x, y, w, h)
        self.text_prog["alpha"].value = float(alpha)
        self.text_vao.render(moderngl.TRIANGLE_STRIP)

    def release_camera_hud(self):
        for t in self._img_tex.values():
            try:
                t.release()
            except Exception:
                pass
        self._img_tex = {}

    # -------------------------------------------------------- yardımcılar
    def _preview_rect(self, snap):
        x, y, w, h = self.PREVIEW_RECT
        size = snap.get("size") if snap else None
        if size:
            fw, fh = size
            h2 = w * fh / float(fw)
            if h2 > h:
                w2 = h * fw / float(fh)
                return W / 2 - w2 / 2, y, w2, h
            return x, y + (h - h2) / 2, w, h2
        return x, y, w, h

    def _brackets(self, x, y, w, h, color, k=26, width=2.0):
        segs = []
        for cx, cy, dx, dy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
            segs += [(cx, cy, cx + dx * k, cy), (cx, cy, cx, cy + dy * k)]
        self.lines(segs, width, color)

    # --------------------------------------------------------- kamera paneli
    @staticmethod
    def _ease(t):
        t = min(1.0, max(0.0, t))
        return 1 - (1 - t) ** 3

    def draw_camera(self, m, now, p=1.0):
        """Kamera paneli. p: açılış ilerlemesi (0..1); kapanışta tersine oynar.
        Açılış: ortada yatay ışık çizgisi uzar → panel dikeyde açılır → görüntü ve yan paneller belirir."""
        cam = self.camera
        snap = cam.snapshot() if cam else {}
        fx, fy, fw, fh = self._preview_rect(snap)
        control = bool(snap.get("control"))
        accent = AMBER if control else CYAN
        e_w = self._ease(p / 0.40)
        e_h = self._ease((p - 0.30) / 0.45)
        a_in = self._ease((p - 0.55) / 0.45)
        cx, cy = fx + fw / 2, fy + fh / 2
        pw, ph = fw * e_w, max(2.0, fh * e_h)
        px, py = cx - pw / 2, cy - ph / 2

        # Arkadaki çekirdeği panelin altında karart (normal karışım), sonra eklemeliye dön.
        self._set_add(False)
        self.rect(px - 12, py - 12, pw + 24, ph + 24, (0.0, 0.01, 0.02, 0.90 * min(1.0, p * 3)))
        self._set_add(True)
        if e_h < 1.0:     # açılış çizgisi
            self.lines([(px, cy, px + pw, cy)], 2.5, _rgba(HOT, 0.9 * (1 - e_h)))
            self.glow(cx, cy, pw * 0.35 + 20, _rgba(accent, 0.35 * (1 - e_h)), 2.5)

        frame = snap.get("frame")
        if frame is not None and a_in > 0 and _cfg("CAMERA_SHOW_PREVIEW", True):
            f = frame.astype("f4")
            gray = f.mean(axis=2, keepdims=True)
            tint = np.array((0.45, 0.88, 1.0), "f4")
            img = (0.35 * f + 0.65 * gray * tint) * 0.55
            self._draw_image("cam", np.clip(img, 0, 255).astype("u1"), fx, fy, fw, fh, a_in)

        # Çerçeve, köşe parantezleri ve tarama çizgisi
        self._brackets(px - 8, py - 8, pw + 16, ph + 16, _rgba(accent, 0.85 * min(1.0, p * 2)), 34, 2.2)
        self.polyline([(px, py), (px + pw, py), (px + pw, py + ph), (px, py + ph)], 1.0,
                      _rgba(accent, 0.18 * e_h), closed=True)
        if e_h >= 1.0:
            sy = py + (now * 0.35 % 1.0) * ph
            self.lines([(px, sy, px + pw, sy)], 1.2, _rgba(accent, 0.22 * a_in))
        if a_in <= 0:
            return

        # Yüz
        fb = snap.get("face_box")
        if fb:
            x0, y0, x1, y1 = fx + fb[0] * fw, fy + fb[1] * fh, fx + fb[2] * fw, fy + fb[3] * fh
            self._brackets(x0 - 6, y0 - 6, x1 - x0 + 12, y1 - y0 + 12, _rgba(ICE, 0.75 * a_in), 16, 1.6)
            from vision.emotion import LABELS as EL
            self.text(EL.get(snap.get("emotion"), ""), (x0 + x1) / 2, y0 - 30, 14, TXT, 0.9 * a_in,
                      align="c", spacing=3)

        # Eller: kemikler, eklemler, parlayan parmak uçları
        for hd in snap.get("hands") or []:
            pts = [(fx + x * fw, fy + y * fh) for x, y in hd["norm"]]
            segs = [(*pts[a], *pts[b]) for a, b in HAND_BONES]
            self.lines(segs, 2.2, _rgba(ICE if not control else AMBER, 0.85 * a_in))
            xs = np.array([q[0] for q in pts], "f4")
            ys = np.array([q[1] for q in pts], "f4")
            cols = np.tile(np.array(_rgba(HOT, 0.9 * a_in), "f4"), (len(pts), 1))
            self.dots(xs, ys, np.full(len(pts), 5.0, "f4"), cols)
            for i in TIPS:
                self.glow(pts[i][0], pts[i][1], 16, _rgba(accent, 0.55 * a_in), 2.2)
            if control:
                ix, iy = pts[8]
                self.ring(ix, iy, 14 + 3 * math.sin(now * 8), 2.0, _rgba(AMBER, 0.9 * a_in))

        # Yan paneller kenarlardan kayarak gelir (yazılar keskin katmanda çizilir)
        self._camera_panels(snap, now, accent, a_in, (1 - a_in) * 60)

    def _camera_panels(self, snap, now, accent, a=1.0, slide=0.0):
        from vision.emotion import LABELS as EL
        from vision.gestures import LABELS as GL
        lx, rx = 40 - slide, W - 280 + slide
        top = 110
        # Sol: jest
        self.text("JEST", lx, top, 11, TXT, 0.5 * a, spacing=4)
        g = snap.get("gesture")
        self.text(GL.get(g, "—") if g else "—", lx, top + 20, 24, (0.9, 0.98, 1.0), 0.95 * a, spacing=2)
        ctl = snap.get("control")
        self.text("MASAÜSTÜ KONTROLÜ", lx, top + 74, 11, TXT, 0.5 * a, spacing=2)
        self.text("AÇIK" if ctl else "KAPALI", lx, top + 92, 16,
                  tuple(AMBER) if ctl else TXT, (0.95 if ctl else 0.6) * a, spacing=2)
        act = snap.get("control_action")
        if ctl and act:
            self.text(act.upper(), lx, top + 116, 12, tuple(AMBER), 0.8 * a)
        hints = ["iki elle KALP", "BOZKURT işareti", "BAŞPARMAK yukarı", "ZAFER (V)", "TAMAM (OK)",
                 "iki elle KARE: kontrol"] if not ctl else             ["işaret ucu: imleç", "çimdik: tık", "çimdik tut: sürükle", "V + yukarı/aşağı: kaydır",
             "açık el savur: Alt+Tab", "yumruk 1 sn / KARE: çık"]
        for i, hline in enumerate(hints):
            self.text(hline, lx, top + 160 + i * 22, 12, TXT, 0.42 * a)
        fps = snap.get("fps") or 0
        self.text(f"KAMERA {fps:.0f} FPS  ·  K / \"kamerayı kapat\"", lx, H - 150, 10, TXT, 0.35 * a,
                  spacing=2)
        if self.camera is None or (not self.camera.running and self.camera.error):
            err = self.camera.error if self.camera else "kapalı"
            self.text("KAMERA: " + str(err)[:60], W / 2, H / 2, 14, (1.0, 0.6, 0.5), 0.9 * a, align="c")
        elif not snap:
            self.text("KAMERA AÇILIYOR…", W / 2, H / 2 - 10, 14, TXT, 0.7 * a, align="c", spacing=4)

        # Sağ: duygu çubukları
        self.text("YÜZ İFADESİ", rx, top, 11, TXT, 0.5 * a, spacing=4)
        emo = snap.get("emotion")
        self.text(EL.get(emo, "—") if snap.get("face_box") else "YÜZ YOK", rx, top + 20, 24,
                  (0.9, 0.98, 1.0), 0.95 * a, spacing=2)
        sc = snap.get("scores") or {}
        y = top + 74
        for key in ("gulme", "mutlu", "saskin", "uzgun", "aglama", "kizgin", "notr"):
            v = float(sc.get(key, 0.0))
            self.text(EL[key], rx, y, 11, TXT, 0.55 * a)
            self.rect(rx + 100, y + 4, 140, 6, _rgba(CYAN, 0.10 * a))
            self.rect(rx + 100, y + 4, 140 * min(1.0, v), 6,
                      _rgba(PINK if key in ("uzgun", "aglama", "kizgin") else accent, 0.85 * a))
            y += 24

        if self.cam_flash and now < self.cam_flash[1]:
            fa = min(1.0, (self.cam_flash[1] - now) / 0.4)
            self.text(self.cam_flash[0], W / 2, 52, 20, (0.92, 0.99, 1.0), 0.95 * fa, align="c", spacing=5)

    # ------------------------------------------------------------- efektler
    def draw_effects(self, now):
        keep = []
        for e in self.effects:
            age = now - e["t0"]
            if age > 2.2:
                continue
            keep.append(e)
            fn = getattr(self, "_fx_" + e["kind"], self._fx_pulse)
            fn(e, age)
        self.effects = keep

    def _fx_pulse(self, e, age, color=ICE):
        k = age / 2.2
        for i in range(3):
            r = 20 + (k * 1.6 - i * 0.18) * 180
            if r > 0:
                self.ring(e["x"], e["y"], r, 2.0, _rgba(color, max(0.0, 0.8 - k) * (1 - i * 0.25)))

    def _fx_kalp(self, e, age):
        k = age / 2.2
        s = 4 + 9 * min(1.0, age / 0.5) + 6 * k
        t = np.linspace(0, TAU, 90, dtype="f4")
        hx = 16 * np.sin(t) ** 3
        hy = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
        beat = 1.0 + 0.12 * math.sin(age * 14) * (1 - k)
        a = max(0.0, 1.0 - k ** 2)
        for j, (sc, al) in enumerate(((1.0, 1.0), (1.25, 0.45), (1.5, 0.2))):
            pts = np.stack([e["x"] + hx * s * sc * beat, e["y"] + hy * s * sc * beat], 1)
            self.polyline(pts, 3.0 - j, _rgba(PINK, a * al), closed=True)
        self.glow(e["x"], e["y"], 90 * beat, _rgba(PINK, 0.35 * a), 2.0)
        rng = np.random.default_rng(e["seed"])
        n = 26
        ang = rng.uniform(0, TAU, n)
        spd = rng.uniform(80, 260, n)
        xs = e["x"] + np.cos(ang) * spd * age
        ys = e["y"] + np.sin(ang) * spd * age - 60 * age
        cols = np.tile(np.array(_rgba(PINK, a), "f4"), (n, 1))
        self.dots(xs.astype("f4"), ys.astype("f4"), np.full(n, 4.0, "f4"), cols)

    def _fx_kurt(self, e, age):
        k = age / 2.2
        a = max(0.0, 1 - k)
        for i in range(4):
            r = 30 + (age * 260 - i * 45)
            if r > 0:
                self.arcs(e["x"], e["y"], r - 2, r + 2, [-TAU / 4 - 0.9 + i * 0.1], 1.8, _rgba(AMBER, a * 0.9))
        # stilize kurt başı (iki kulak + burun)
        s = 60 * min(1.0, age / 0.4)
        head = [(-0.6, 0.2), (-0.75, -0.9), (-0.25, -0.35), (0.25, -0.35), (0.75, -0.9), (0.6, 0.2),
                (0.0, 0.95)]
        pts = [(e["x"] + hx * s, e["y"] + hy * s) for hx, hy in head]
        self.polyline(pts, 2.5, _rgba(AMBER, a), closed=True)
        self.glow(e["x"], e["y"], 110, _rgba(AMBER, 0.3 * a), 2.0)

    def _fx_kare(self, e, age):
        snap = self.camera.snapshot() if self.camera else {}
        px, py, pw, ph = self._preview_rect(snap)
        k = min(1.0, age / 0.45)
        ease = 1 - (1 - k) ** 3
        grow = (1 - ease) * 300
        a = max(0.0, 1.0 - max(0.0, age - 0.9) / 1.3)
        self._brackets(px - grow, py - grow, pw + 2 * grow, ph + 2 * grow, _rgba(AMBER, a), 60, 3.0)

    def _fx_bas_parmak(self, e, age):
        k = min(1.0, age / 0.5)
        a = max(0.0, 1 - age / 2.2)
        p = [(-40, 0), (-10, 30), (50, -40)]
        pts = [(e["x"] + x, e["y"] + y) for x, y in p]
        if k < 0.4:
            t = k / 0.4
            pts = [pts[0], (pts[0][0] + (pts[1][0] - pts[0][0]) * t, pts[0][1] + (pts[1][1] - pts[0][1]) * t)]
        else:
            t = (k - 0.4) / 0.6
            pts = [pts[0], pts[1], (pts[1][0] + (pts[2][0] - pts[1][0]) * t, pts[1][1] + (pts[2][1] - pts[1][1]) * t)]
        self.polyline(pts, 6.0, _rgba(GREEN, a))
        self.ring(e["x"], e["y"], 70, 2.0, _rgba(GREEN, a * 0.6))

    def _fx_zafer(self, e, age):
        a = max(0.0, 1 - age / 2.2)
        segs = []
        for i in range(12):
            ang = i * TAU / 12 + age
            r0, r1 = 30 + age * 120, 60 + age * 200
            segs.append((e["x"] + math.cos(ang) * r0, e["y"] + math.sin(ang) * r0,
                         e["x"] + math.cos(ang) * r1, e["y"] + math.sin(ang) * r1))
        self.lines(segs, 2.0, _rgba(ICE, a))

    def _fx_tamam(self, e, age):
        self._fx_pulse(e, age, GREEN)

    def _fx_rock(self, e, age):
        self._fx_pulse(e, age, AMBER)

    # ------------------------------------------------------------ hologram
    def hologram_active(self, now):
        return now < self.holo_until

    def draw_hologram(self, now):
        el = now - self.holo_start
        fade = min(1.0, el / 0.6, max(0.0, (self.holo_until - now) / 0.8))
        cx, base_y = 470.0, 600.0
        # zemin platformu: dönen kesikli elipsler
        for i, (rx, ry, al) in enumerate(((150, 30, 0.8), (190, 40, 0.45), (230, 50, 0.25))):
            t = np.linspace(0, TAU, 120, dtype="f4")
            pts = np.stack([cx + np.cos(t) * rx, base_y + np.sin(t) * ry], 1)
            on = (np.sin(t * (8 + i * 4) + now * (2 - i)) > 0)
            segs = [(*pts[j], *pts[j + 1]) for j in range(len(pts) - 1) if on[j]]
            if segs:
                self.lines(segs, 2.0, _rgba(CYAN, al * fade))
        self.glow(cx, base_y, 220, _rgba(CYAN, 0.25 * fade), 2.4)

        frame = self.holo.frame_at(el)
        if frame is not None:
            fh, fw = frame.shape[:2]
            hh = 470.0
            ww = hh * fw / fh
            flick = 0.92 + 0.08 * math.sin(now * 31) * math.sin(now * 7)
            self._draw_image("holo", frame, cx - ww / 2, base_y - hh + 10, ww, hh, fade * flick)
            sy = base_y - hh + ((now * 0.5) % 1.0) * hh
            self.lines([(cx - ww / 2, sy, cx + ww / 2, sy)], 1.5, _rgba(ICE, 0.35 * fade))
        elif self.holo.error:
            self.text("HOLOGRAM: " + self.holo.error[:50], cx, 380, 12, (1, 0.6, 0.5), fade, align="c")
        else:
            self.text("HOLOGRAM YÜKLENİYOR…", cx, 380, 12, TXT, 0.7 * fade, align="c", spacing=3)

        # sağdaki durum paneli
        x, y = 720, 170
        self.lines([(x - 20, y - 10, x - 20, y + 330)], 1.0, _rgba(CYAN, 0.35 * fade))
        self.text("ZIRH DURUMU", x, y, 13, TXT, 0.6 * fade, spacing=6)
        self.text("MARK · SLOV STUDIO", x, y + 24, 22, (0.9, 0.98, 1.0), 0.95 * fade, spacing=3)
        status = self.holo_status or "—"
        parts = [p.strip() for p in status.split("|") if p.strip()]
        unconfigured = "ayarlanmamis" in status.lower() or "ayarlanmamış" in status.lower()
        rows = []
        if unconfigured:
            rows.append(("BAĞLANTI", "YAPILANDIRILMAMIŞ", (1.0, 0.7, 0.4)))
            rows.append(("İPUCU", "config_local.py: HELMET_WIFI_IP / HELMET_BT_PORT", TXT))
        else:
            for p in parts:
                k, _, v = p.partition(":")
                bad = "hata" in v.lower()
                rows.append((k.strip().upper() or "DURUM", (v or p).strip()[:44],
                             (1.0, 0.55, 0.45) if bad else (0.6, 1.0, 0.8)))
        cur = self.cur if hasattr(self, "cur") else {}
        temp = cur.get("temp")
        rows.append(("JARVIS ÇEKİRDEĞİ", f"CPU {cur.get('cpu') or 0:.0f}% · RAM {cur.get('ram') or 0:.0f}%"
                     + (f" · {temp:.0f}°C" if temp else ""), TXT))
        yy = y + 76
        reveal = int(el / 0.25)
        for i, (k, v, col) in enumerate(rows[:max(0, reveal)]):
            self.text(k, x, yy, 11, TXT, 0.5 * fade, spacing=2)
            self.text(v, x, yy + 16, 16, col, 0.95 * fade)
            # küçük ilerleme çubuğu süsü
            p = min(1.0, (el - i * 0.25) / 0.6)
            self.rect(x, yy + 42, 300 * p, 2, _rgba(CYAN, 0.45 * fade))
            yy += 62
        # MK42 kask tanılama görseli (referans: assets/referans/kask_tanilama_mk42.jpg)
        helmet = self.still_helmet.get()
        if helmet is not None:
            hh_, hw_ = helmet.shape[:2]
            iw = 280.0
            ih = iw * hh_ / hw_
            ix, iy = W - iw - 40, H - ih - 70
            self.text("MK42 · KASK TANILAMA", ix, iy - 22, 10, TXT, 0.5 * fade, spacing=3)
            self._brackets(ix - 6, iy - 6, iw + 12, ih + 12, _rgba(CYAN, 0.5 * fade), 14, 1.2)
            self._draw_image("helmet", helmet, ix, iy, iw, ih, 0.9 * fade)

    # ---------------------------------------------------------- açılış
    BOOT_S = 5.5
    BOOT_STEPS = ("SES MODÜLLERİ", "HAFIZA ÇEKİRDEĞİ", "GÖRÜŞ SİSTEMİ", "AĞ BAĞLANTISI",
                  "ZIRH ARAYÜZÜ")

    def start_boot(self):
        self.boot_start = time.time()
        self.still_reactor.get()

    def boot_active(self, now):
        return self.boot_start is not None and now - self.boot_start < self.BOOT_S

    def draw_boot(self, now):
        """Açılış: ark reaktörü hologramı, dönen halkalar ve sırayla gelen sistem kontrolleri."""
        el = now - self.boot_start
        fade = min(1.0, el / 0.8, max(0.0, (self.BOOT_S - el) / 0.9))
        cx, cy = W / 2, H / 2 - 20
        grow = self._ease(el / 1.4)
        for i, (r, wd, sp) in enumerate(((205, 1.5, 0.7), (232, 1.0, -0.45), (262, 3.0, 0.3))):
            starts = [now * sp + i + k * TAU / 3 for k in range(3)]
            self.arcs(cx, cy, r - wd, r + wd, starts, TAU / 3 * 0.72 * grow, _rgba(CYAN, 0.55 * fade))
        ticks = []
        for k in range(72):
            ang = k * TAU / 72 + now * 0.1
            r0 = 284 if k % 6 else 278
            ticks.append((cx + math.cos(ang) * r0, cy + math.sin(ang) * r0,
                          cx + math.cos(ang) * 290, cy + math.sin(ang) * 290))
        self.lines(ticks, 1.0, _rgba(ICE, 0.35 * fade * grow))
        self.glow(cx, cy, 180, _rgba(CYAN, 0.22 * fade), 2.2)

        img = self.still_reactor.get()
        if img is not None:
            ih, iw = img.shape[:2]
            hh = 230.0 * (0.85 + 0.15 * grow)
            ww = hh * iw / ih
            flick = 0.9 + 0.1 * math.sin(now * 37) * math.sin(now * 5)
            self._draw_image("boot", img, cx - ww / 2, cy - hh / 2, ww, hh, fade * flick * grow)
            sy = cy - hh / 2 + ((el * 0.6) % 1.0) * hh
            self.lines([(cx - ww / 2, sy, cx + ww / 2, sy)], 1.2, _rgba(ICE, 0.3 * fade))

        self.text("J . A . R . V . I . S .", cx, 36, 20, (0.9, 0.98, 1.0), 0.9 * fade, align="c", spacing=4)
        self.text("SLOV STUDIO  ·  SİSTEM BAŞLATILIYOR", cx, 66, 11, TXT, 0.5 * fade, align="c", spacing=4)
        for i, step in enumerate(self.BOOT_STEPS):
            t0 = 0.5 + i * 0.55
            if el < t0:
                break
            a = min(1.0, (el - t0) / 0.25) * fade
            done = el > t0 + 0.45
            y = 230 + i * 30
            self.text(step, 60, y, 12, TXT, 0.6 * a, spacing=2)
            self.text("HAZIR" if done else "…", 300, y, 12, (0.6, 1.0, 0.8) if done else TXT, a, align="r",
                      spacing=2)
            self.rect(60, y + 20, 240 * min(1.0, (el - t0) / 0.45), 1.5, _rgba(CYAN, 0.5 * a))
        if el > 3.6:
            a = min(1.0, (el - 3.6) / 0.4) * fade
            self.text("TÜM SİSTEMLER ÇEVRİMİÇİ", cx, H - 110, 16, (0.9, 0.98, 1.0), a, align="c", spacing=6)

    def _greet(self):
        """Açılışta klasik JARVIS selamı (ses motoru ısınsın diye kısa bekler)."""
        from core import events
        from core.greetings import greeting
        time.sleep(1.8)
        events.publish("GREET", greeting(extra=_cfg("GREETING_EXTRA", [])))

    # ===================================================== geniş kamera modu
    WIDE_IN_S = 0.8

    def open_wide_camera(self):
        """Tam ekran kamera: tüm vücut iskeleti + elle kontrol edilen 3B nesne."""
        from vision.object3d import HoloObject
        if self.holo_obj is None:
            self.holo_obj = HoloObject()
        if not self.cam_wide:
            self.cam_wide = True
            self.wide_t = time.time()
        self.open_camera_panel()
        self._apply_wide_flags()

    def close_wide_camera(self):
        self.cam_wide = False
        self._apply_wide_flags()

    def toggle_wide_camera(self):
        if self.cam_wide and self.cam_open:
            self.close_camera_panel()
        else:
            self.open_wide_camera()

    def _apply_wide_flags(self):
        cam = self.camera
        if cam is not None and hasattr(cam, "pose_enabled"):
            wide = bool(self.cam_wide)
            cam.pose_enabled = wide
            cam.control_allowed = not wide          # geniş modda çimdik = nesne, fare değil

    def wide_rect(self, snap):
        """4:3 kamera görüntüsü 16:9 ekranı genişlikte doldurur (üst/alt kırpılır)."""
        fw, fh = snap.get("size") or (640, 480)
        h = W * fh / float(fw)
        return 0.0, (H - h) / 2, float(W), h

    def draw_wide(self, now, p):
        from vision import body as B
        from vision import gestures as G
        from vision.emotion import LABELS as EL
        from vision.object3d import SHAPE_LABEL, HoloObject
        if self.holo_obj is None:
            self.holo_obj = HoloObject()
        cam = self.camera
        self._apply_wide_flags()
        snap = cam.snapshot() if cam else {}
        rx, ry, rw, rh = self.wide_rect(snap)
        pw_ = min(1.0, (now - self.wide_t) / self.WIDE_IN_S)
        a = self._ease(min(p, pw_))

        self._set_add(False)
        self.rect(0, 0, W, H, (0.0, 0.005, 0.01, 0.94 * min(1.0, a * 2)))
        self._set_add(True)
        frame = snap.get("frame")
        if frame is not None:
            f = frame.astype("f4")
            gray = f.mean(axis=2, keepdims=True)
            img = (0.40 * f + 0.60 * gray * np.array((0.45, 0.88, 1.0), "f4")) * 0.42
            self._draw_image("wide", np.clip(img, 0, 255).astype("u1"), rx, ry, rw, rh, a)
        # açılış: ekran kenarlarına doğru açılan köşe parantezleri
        inset = 220 * (1 - a) + 18
        self._brackets(inset, inset * 0.56, W - 2 * inset, H - 2 * inset * 0.56, _rgba(CYAN, 0.8 * a), 46, 2.4)
        sy = (now * 0.25 % 1.0) * H
        self.lines([(0, sy, W, sy)], 1.2, _rgba(CYAN, 0.15 * a))

        def P(x, y):
            return rx + x * rw, ry + y * rh

        # Tüm vücut iskeleti
        body = snap.get("body")
        if body:
            segs = [(*P(*body[i][:2]), *P(*body[j][:2])) for i, j in B.POSE_BONES
                    if body[i][2] > 0.5 and body[j][2] > 0.5]
            if segs:
                self.lines(segs, 3.0, _rgba(AMBER, 0.75 * a))
            for i in (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28):
                if body[i][2] > 0.5:
                    x, y = P(*body[i][:2])
                    self.glow(x, y, 14, _rgba(AMBER, 0.45 * a), 2.2)

        # Eller
        hands = [hd["norm"] for hd in snap.get("hands") or []]
        for h in hands:
            pts = [P(x, y) for x, y in h]
            self.lines([(*pts[i], *pts[j]) for i, j in HAND_BONES], 2.0, _rgba(ICE, 0.85 * a))
            for i in TIPS:
                self.glow(pts[i][0], pts[i][1], 12, _rgba(CYAN, 0.5 * a), 2.2)

        # 3B nesne: ellerle güncelle ve çiz
        obj = self.holo_obj
        dt = now - getattr(self, "_wide_last", now)
        self._wide_last = now
        fw, fh = snap.get("size") or (640, 480)
        aspect = fw / float(fh)
        gests = [G.classify_hand([(x * aspect, y) for x, y in h]) for h in hands]
        obj.update(hands, gests, dt, now, aspect)
        self._draw_object(obj, (rx, ry, rw, rh), a)

        # Bilgi yazıları
        self.text("GENİŞ KAMERA", 40, 34, 13, TXT, 0.7 * a, spacing=5)
        posture = snap.get("posture")
        self.text("VÜCUT: " + (B.LABELS.get(posture, "—") if body else "GÖRÜNMÜYOR"), 40, 58, 16,
                  (1.0, 0.8, 0.5), 0.9 * a, spacing=2)
        self.text("YÜZ: " + EL.get(snap.get("emotion"), "—"), 40, 84, 12, TXT, 0.6 * a, spacing=2)
        self.text(f"{SHAPE_LABEL[obj.shape]}  ·  BOYUT {obj.scale:.2f}  ·  {obj.sx:.2f} x {obj.sy:.2f}",
                  W - 40, 34, 13, (0.9, 0.98, 1.0), 0.85 * a, align="r", spacing=2)
        if obj.mode:
            self.text(obj.mode, W - 40, 58, 16, tuple(CYAN), 0.9 * a, align="r", spacing=3)
        hints = ("ÇİMDİK sürükle: taşı  ·  İKİ EL ÇİMDİK: boyut / ger / döndür  ·  AÇIK EL savur: çevir  ·  "
                 "V + yukarı/aşağı: yuvarlaklık  ·  OK: şekil  ·  YUMRUK: sıfırla  ·  G: kapat")
        self.text(hints, W / 2, H - 92, 11, TXT, 0.45 * a, align="c")
        if self.camera is None or (not self.camera.running and self.camera.error):
            err = self.camera.error if self.camera else "kapalı"
            self.text("KAMERA: " + str(err)[:60], W / 2, H / 2, 14, (1.0, 0.6, 0.5), 0.9 * a, align="c")

    def _draw_object(self, obj, rect, a):
        pts2, depth, edges, tris, v3 = obj.project(rect)
        col = AMBER if obj.grabbed else CYAN
        # yüzler: basit ışıklandırmalı yarı saydam üçgenler
        if len(tris):
            t = np.asarray(tris)
            n = np.cross(v3[t[:, 1]] - v3[t[:, 0]], v3[t[:, 2]] - v3[t[:, 0]])
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
            light = np.clip(np.abs(n @ np.array([-0.4, -0.6, -0.7], "f4")), 0, 1)
            cols = np.zeros((len(t), 4), "f4")
            cols[:, :3] = col
            dens = min(1.0, max(0.12, 12.0 / len(t)))      # yoğun ağda üst üste binip patlamasın
            cols[:, 3] = (0.05 + 0.25 * light) * dens * a
            self.tris(pts2[t].reshape(-1, 2), np.repeat(cols, 3, 0))
        # kenarlar: öndekiler parlak, arkadakiler sönük
        e = np.asarray(edges)
        dz = (depth[e[:, 0]] + depth[e[:, 1]]) / 2
        span = max(float(np.ptp(depth)), 1e-3)
        front = 1.0 - (dz - depth.min()) / span
        ecol = np.zeros((len(e), 4), "f4")
        ecol[:, :3] = col
        k = min(1.0, max(0.40, 90.0 / len(e)))
        ecol[:, 3] = (0.10 + 0.80 * front) * k * a
        self.lines(np.hstack([pts2[e[:, 0]], pts2[e[:, 1]]]), 1.6, ecol)
        cx = rect[0] + obj.x * rect[2]
        cy = rect[1] + obj.y * rect[3]
        self.glow(cx, cy, obj.BASE * obj.scale * rect[3] * 1.4, _rgba(col, 0.18 * a), 2.0)

    # ================================================ masaüstü logosu bağlantısı
    def start_logo_link(self):
        """Masaüstü logosundan komut al (UDP 50510), logoya durum gönder (UDP 50511)."""
        import socket

        def listen():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.bind(("127.0.0.1", 50510))
            except OSError as exc:
                print("[LOGO] komut portu açılamadı:", exc)
                return
            while self.running:
                try:
                    data, _ = s.recvfrom(128)
                except OSError:
                    break
                from core import events
                events.publish("LOGO", data.decode("utf-8", "ignore").strip())

        def report():
            out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            while self.running:
                try:
                    st = self.state()
                    if st == "idle" and self.cam_open:
                        st = "camera"
                    out.sendto(st.encode(), ("127.0.0.1", 50511))
                except Exception:
                    pass
                time.sleep(0.3)

        for fn in (listen, report):
            threading.Thread(target=fn, daemon=True).start()

    def handle_logo_command(self, cmd):
        if cmd == "kamera":
            if self.cam_open and not self.cam_wide:
                self.close_camera_panel()
            else:
                self.close_wide_camera()
                self.open_camera_panel()
        elif cmd == "genis":
            self.toggle_wide_camera()
        elif cmd == "ekran":
            self._start_query("Ekranıma bak ve ne gördüğünü kısaca anlat.")
