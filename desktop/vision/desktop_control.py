"""İki elle KARE yapınca açılan masaüstü kontrolü.

Kontrol modunda (tek el yeterli):
  işaret parmağı ucu      → fare imleci
  başparmak+işaret çimdik → sol tık (kısa) / sürükle (0.5 sn'den uzun tut)
  ZAFER (V) + yukarı/aşağı → kaydırma
  AÇIK EL sağa/sola hızlı savur → Alt+Tab ile uygulama değiştir
  YUMRUK 1 sn tut ya da tekrar KARE → kontrol modundan çık

Güvenlik: pyautogui FAILSAFE açık — fareyi ekranın köşesine götürürsen durur.
"""
import time

from vision import gestures as G


class _PyAutoGuiBackend:
    def __init__(self):
        import pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0
        self.p = pyautogui

    def size(self):
        return self.p.size()

    def move(self, x, y):
        self.p.moveTo(x, y, _pause=False)

    def down(self):
        self.p.mouseDown(_pause=False)

    def up(self):
        self.p.mouseUp(_pause=False)

    def click(self):
        self.p.click(_pause=False)

    def scroll(self, amount):
        self.p.scroll(int(amount), _pause=False)

    def hotkey(self, *keys):
        self.p.hotkey(*keys)


class DesktopController:
    BOX = (0.18, 0.15, 0.82, 0.80)   # kameranın bu bölgesi tüm ekrana eşlenir
    SMOOTH = 0.35
    DRAG_AFTER = 0.5
    EXIT_FIST = 1.0
    SWIPE_SPEED = 2.2                 # kare genişliği / sn
    SCROLL_GAIN = 40

    def __init__(self, backend=None):
        self._backend = backend
        self.active = False
        self.cursor = None
        self.pinch_since = None
        self.dragging = False
        self.fist_since = None
        self.scroll_ref = None
        self.swipe_hist = []
        self.last_toggle = 0.0
        self.last_swipe = 0.0
        self.status = ""

    @property
    def backend(self):
        if self._backend is None:
            self._backend = _PyAutoGuiBackend()
        return self._backend

    def toggle(self, now=None):
        now = time.time() if now is None else now
        if now - self.last_toggle < 1.5:
            return self.active
        self.last_toggle = now
        self.active = not self.active
        self._release()
        self.cursor = None
        self.status = "KONTROL MODU AÇIK" if self.active else "KONTROL MODU KAPALI"
        return self.active

    def _release(self):
        if self.dragging:
            try:
                self.backend.up()
            except Exception:
                pass
        self.dragging = False
        self.pinch_since = None
        self.fist_since = None
        self.scroll_ref = None
        self.swipe_hist = []

    def _to_screen(self, nx, ny):
        x0, y0, x1, y1 = self.BOX
        u = min(1.0, max(0.0, (nx - x0) / (x1 - x0)))
        v = min(1.0, max(0.0, (ny - y0) / (y1 - y0)))
        sw, sh = self.backend.size()
        # FAILSAFE köşesine yanlışlıkla gitmemek için 2 px içeride tut.
        return 2 + u * (sw - 5), 2 + v * (sh - 5)

    def update(self, hand_norm, gesture, now=None):
        """hand_norm: 21 noktanın (0..1 normalize x, y) listesi (ayna görüntü). Bir şey
        yaptıysa kısa açıklama döner."""
        now = time.time() if now is None else now
        if not self.active or not hand_norm:
            if self.active:
                self._release()
            return None
        p = hand_norm
        did = None

        # Çıkış: yumruk tut.
        if gesture == "yumruk":
            if self.fist_since is None:
                self.fist_since = now
            if now - self.fist_since >= self.EXIT_FIST:
                self.active = False
                self._release()
                self.status = "KONTROL MODU KAPALI"
                return "çıkış"
            return None
        self.fist_since = None

        # Uygulama değiştir: açık el hızlı yatay savurma.
        if gesture == "acik_el":
            self.swipe_hist.append((now, p[0][0]))
            self.swipe_hist = [(t, x) for t, x in self.swipe_hist if now - t < 0.35]
            if len(self.swipe_hist) >= 3 and now - self.last_swipe > 1.0:
                dt = self.swipe_hist[-1][0] - self.swipe_hist[0][0]
                dx = self.swipe_hist[-1][1] - self.swipe_hist[0][1]
                if dt > 0 and abs(dx) / dt > self.SWIPE_SPEED:
                    self.last_swipe = now
                    self.swipe_hist = []
                    self.backend.hotkey("alt", "tab")
                    return "uygulama değişti"
            return None
        self.swipe_hist = []

        # Kaydırma: zafer işareti + dikey hareket.
        if gesture == "zafer":
            y = p[G.INDEX[3]][1]
            if self.scroll_ref is None:
                self.scroll_ref = y
            dy = self.scroll_ref - y
            if abs(dy) > 0.03:
                self.backend.scroll(dy * self.SCROLL_GAIN)
                self.scroll_ref = y
                return "kaydır"
            return None
        self.scroll_ref = None

        # İmleç: işaret ucu (çimdikte başparmak-işaret ortası, daha kararlı).
        pinch = G.is_pinch(p)
        tip = p[G.INDEX[3]]
        if pinch:
            th = p[G.THUMB[3]]
            tip = ((tip[0] + th[0]) / 2, (tip[1] + th[1]) / 2)
        tx, ty = self._to_screen(*tip)
        if self.cursor is None:
            self.cursor = (tx, ty)
        else:
            cx, cy = self.cursor
            k = self.SMOOTH
            self.cursor = (cx + (tx - cx) * k, cy + (ty - cy) * k)
        self.backend.move(*self.cursor)

        if pinch:
            if self.pinch_since is None:
                self.pinch_since = now
            elif not self.dragging and now - self.pinch_since >= self.DRAG_AFTER:
                self.backend.down()
                self.dragging = True
                did = "sürükle"
        else:
            if self.pinch_since is not None:
                if self.dragging:
                    self.backend.up()
                    did = "bırak"
                else:
                    self.backend.click()
                    did = "tık"
            self.pinch_since = None
            self.dragging = False
        return did
