"""JARVIS v2.8 — masaüstünün sağ üstünde duran küçük, her zaman üstte JARVIS logosu.

Ayrı bir süreç olarak çalışır (main.py başlatır, JARVIS kapanınca kendisi de kapanır).
  Sol tık        → JARVIS penceresini öne getir
  Sürükle        → logoyu taşı (yeri hatırlanır: data/logo_konum.json)
  Sağ tık        → menü: göster · kamera · geniş kamera · ekrana bak · gizle
Logo, JARVIS'in durumuna göre ışır: dinlerken yeşil-mavi, düşünürken hızlı döner,
konuşurken nabız gibi atar.

HUD ile iletişim yerel UDP (yalnızca 127.0.0.1): komut → 50510, durum ← 50511.
"""
import ctypes
import json
import math
import os
import socket
import sys
import time
import tkinter as tk
from pathlib import Path

CMD_PORT = 50510
STATE_PORT = 50511
SIZE = 58
KEY = "#010203"                      # saydam renk anahtarı
DATA = Path(__file__).resolve().parents[1] / "data"
POS_FILE = DATA / "logo_konum.json"

STATE_COLORS = {
    "idle": ("#0bc8ff", 0.35),
    "listening": ("#38ffcf", 1.2),
    "thinking": ("#8fdcff", 3.0),
    "speaking": ("#bff4ff", 0.8),
    "camera": ("#ffb040", 0.6),
}


def send_cmd(cmd):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(cmd.encode("utf-8"), ("127.0.0.1", CMD_PORT))
        s.close()
    except OSError:
        pass


def show_jarvis_window():
    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, "JARVIS")
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)               # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True


def _parent_alive(pid):
    if not pid:
        return True
    try:
        import psutil
        return psutil.pid_exists(pid)
    except Exception:
        return True


class Logo:
    def __init__(self, parent_pid=0):
        self.parent_pid = parent_pid
        self.root = tk.Tk()
        self.root.title("JARVIS Logo")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        self.root.configure(bg=KEY)
        x, y = self._load_pos()
        self.root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
        self.c = tk.Canvas(self.root, width=SIZE, height=SIZE, bg=KEY, highlightthickness=0)
        self.c.pack()
        self.state, self.state_at = "idle", 0.0
        self.angle = 0.0
        self._drag = None
        self._moved = False
        self.c.bind("<ButtonPress-1>", self._press)
        self.c.bind("<B1-Motion>", self._motion)
        self.c.bind("<ButtonRelease-1>", self._release)
        self.c.bind("<Button-3>", self._menu)
        self.menu = tk.Menu(self.root, tearoff=0, bg="#06121a", fg="#bfefff",
                            activebackground="#0b3a52", activeforeground="#ffffff")
        self.menu.add_command(label="JARVIS'i göster", command=show_jarvis_window)
        self.menu.add_command(label="Kamera aç / kapat", command=lambda: send_cmd("kamera"))
        self.menu.add_command(label="Geniş kamera (vücut + küp)", command=lambda: send_cmd("genis"))
        self.menu.add_command(label="Ekranıma bak", command=lambda: send_cmd("ekran"))
        self.menu.add_separator()
        self.menu.add_command(label="Logoyu gizle", command=self.root.destroy)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind(("127.0.0.1", STATE_PORT))
            self.sock.setblocking(False)
        except OSError:
            self.sock = None
        self.t0 = time.time()
        self._last_check = 0.0
        self.tick()

    # ------------------------------------------------------------ konum
    def _load_pos(self):
        sw, _ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        try:
            d = json.loads(POS_FILE.read_text(encoding="utf-8"))
            return int(d["x"]), int(d["y"])
        except Exception:
            return sw - SIZE - 330, 10          # sağ üst, sağdaki masaüstü simge sütunlarının solunda

    def _save_pos(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            POS_FILE.write_text(json.dumps({"x": self.root.winfo_x(), "y": self.root.winfo_y()}),
                                encoding="utf-8")
        except Exception:
            pass

    def _press(self, e):
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())
        self._moved = False

    def _motion(self, e):
        if not self._drag:
            return
        sx, sy, wx, wy = self._drag
        dx, dy = e.x_root - sx, e.y_root - sy
        if abs(dx) + abs(dy) > 3:
            self._moved = True
        self.root.geometry(f"+{wx + dx}+{wy + dy}")

    def _release(self, _e):
        if self._moved:
            self._save_pos()
        elif not show_jarvis_window():
            send_cmd("goster")
        self._drag = None

    def _menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------- çizim
    def _read_state(self):
        if not self.sock:
            return
        try:
            while True:
                data, _ = self.sock.recvfrom(64)
                self.state = data.decode("utf-8", "ignore").strip() or "idle"
                self.state_at = time.time()
        except (BlockingIOError, OSError):
            pass
        if time.time() - self.state_at > 3:
            self.state = "idle"

    def draw(self):
        c = self.c
        c.delete("all")
        t = time.time() - self.t0
        color, speed = STATE_COLORS.get(self.state, STATE_COLORS["idle"])
        self.angle += speed * 4.0
        m = SIZE / 2
        pulse = 1.0 + (0.12 * math.sin(t * 9) if self.state == "speaking" else 0.04 * math.sin(t * 2))
        # dış bölmeli halka
        for k in range(3):
            c.create_arc(4, 4, SIZE - 4, SIZE - 4, start=self.angle + k * 120, extent=78,
                         style="arc", outline=color, width=3)
        # iç ince halka (ters döner)
        c.create_arc(12, 12, SIZE - 12, SIZE - 12, start=-self.angle * 1.6, extent=250,
                     style="arc", outline=color, width=1)
        # ark reaktörü çekirdeği
        r = 8 * pulse
        c.create_oval(m - r - 3, m - r - 3, m + r + 3, m + r + 3, outline="#06506a", width=2)
        c.create_oval(m - r, m - r, m + r, m + r, fill=color, outline="#ffffff", width=1)
        c.create_oval(m - r * 0.45, m - r * 0.45, m + r * 0.45, m + r * 0.45, fill="#ffffff", outline="")

    def tick(self):
        self._read_state()
        self.draw()
        now = time.time()
        if now - self._last_check > 2.0:
            self._last_check = now
            if not _parent_alive(self.parent_pid):
                self.root.destroy()
                return
            self.root.attributes("-topmost", True)
        self.root.after(33, self.tick)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Logo(int(sys.argv[1]) if len(sys.argv) > 1 else 0).run()
