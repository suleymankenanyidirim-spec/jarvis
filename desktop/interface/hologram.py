"""Zırh hologramı: assets/hologram/zirh_360.mp4 karelere bölünür ve döngüde oynatılır.

Video siyah zeminde camgöbeği bir zırhın 360° dönüşü. Kareler belleğe bir kez
yüklenir (arka planda); HUD her karede uygun kareyi tek bir GPU dokusuna yazar ve
eklemeli karışımla çizer: siyah = saydam, böylece zırh HUD'un üstünde süzülür.
"""
import threading
from pathlib import Path

import numpy as np

ASSET = Path(__file__).resolve().parents[1] / "assets" / "hologram" / "zirh_360.mp4"


def load_frames(path=ASSET, height=380, tint=(0.55, 1.0, 1.0)):
    """Videoyu karelere böl → (kareler[N,H,W,3] uint8, fps). Hologram tonu uygulanır."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Hologram videosu açılamadı: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    frames = []
    tint = np.array(tint, "f4")
    while True:
        ok, f = cap.read()
        if not ok:
            break
        f = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        w = int(f.shape[1] * height / f.shape[0])
        f = cv2.resize(f, (w, height), interpolation=cv2.INTER_AREA).astype("f4") / 255.0
        lum = f.max(axis=2, keepdims=True)
        # Videodaki rengi koru, hafif camgöbeğine çek; çok koyu pikselleri tamamen sil
        # (sıkıştırma gürültüsü siyah zeminde kare kare titremesin).
        col = 0.6 * f + 0.4 * lum * tint
        col *= np.clip((lum - 0.06) / 0.10, 0.0, 1.0)
        frames.append((np.clip(col, 0, 1) * 255).astype("u1"))
    cap.release()
    if not frames:
        raise RuntimeError("Hologram videosunda kare yok.")
    return np.stack(frames), float(fps)


class Hologram:
    def __init__(self, path=ASSET):
        self.path = path
        self.frames = None
        self.fps = 15.0
        self.error = None
        self._loading = False

    def ensure_loaded(self):
        if self.frames is not None or self._loading:
            return
        self._loading = True

        def work():
            try:
                self.frames, self.fps = load_frames(self.path)
            except Exception as exc:
                self.error = str(exc)
                print("[HOLOGRAM]", exc)
            finally:
                self._loading = False

        threading.Thread(target=work, daemon=True).start()

    @property
    def ready(self):
        return self.frames is not None

    def frame_at(self, t):
        if self.frames is None:
            return None
        return self.frames[int(t * self.fps) % len(self.frames)]


REF_DIR = Path(__file__).resolve().parents[1] / "assets" / "referans"


def load_still(name, crop=None, height=300, tint=(0.55, 1.0, 1.0), keep=0.35):
    """Referans görseli (assets/referans/) hologram dokusuna çevirir: koyu zemin silinir
    (eklemeli çizimde saydam olur), çizgiler camgöbeğine çekilir. `keep`: en parlak
    piksellerin ne kadarı kalsın (0.35 = en parlak %35)."""
    import cv2
    data = np.fromfile(str(REF_DIR / name), dtype=np.uint8)      # Türkçe yol güvenli okuma
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Görsel açılamadı: {REF_DIR / name}")
    if crop:
        x0, y0, x1, y1 = crop
        img = img[y0:y1, x0:x1]
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    w = int(img.shape[1] * height / img.shape[0])
    f = cv2.resize(img, (w, height), interpolation=cv2.INTER_AREA).astype("f4") / 255.0
    lum = f.max(axis=2, keepdims=True)
    thr = float(np.quantile(lum, 1.0 - keep))
    mask = np.clip((lum - thr) / max(0.08, 1.0 - thr) * 1.6, 0.0, 1.0)
    col = (0.5 * f + 0.5 * lum * np.array(tint, "f4")) * mask
    return (np.clip(col, 0, 1) * 255).astype("u1")


class Still:
    """Tembel yüklenen tek kare hologram görseli."""

    def __init__(self, name, crop=None, height=300):
        self.name, self.crop, self.height = name, crop, height
        self.image = None
        self.error = None

    def get(self):
        if self.image is None and self.error is None:
            try:
                self.image = load_still(self.name, self.crop, self.height)
            except Exception as exc:
                self.error = str(exc)
                print("[GÖRSEL]", exc)
        return self.image
