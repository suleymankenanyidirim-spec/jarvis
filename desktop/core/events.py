"""JARVIS v2.8 — modüller arası küçük olay kutusu.

Araçlar (ör. helmet_control) ve kamera iş parçacığı HUD'a buradan haber verir;
HUD her karede `drain()` ile olayları alır. STATE, son bilinen anlık durumları
(duygu, jest, kamera açık mı) tutar; beyin bunu bağlam olarak kullanır.
"""
import threading
import time
from collections import deque

_lock = threading.Lock()
_queue = deque(maxlen=200)

STATE = {
    "camera_on": False,
    "emotion": None,          # "mutlu", "uzgun", ...
    "emotion_at": 0.0,
    "gesture": None,
    "gesture_at": 0.0,
    "control_mode": False,
}


def publish(kind, value=None):
    with _lock:
        _queue.append((kind, value))


def drain():
    with _lock:
        items = list(_queue)
        _queue.clear()
    return items


def set_state(**values):
    with _lock:
        STATE.update(values)


def camera_context(max_age=120):
    """Beyne verilecek kısa kamera bağlamı (yoksa boş metin)."""
    if not STATE.get("camera_on"):
        return ""
    now = time.time()
    parts = []
    emo = STATE.get("emotion")
    if emo and now - STATE.get("emotion_at", 0) < max_age:
        parts.append(f"kullanıcının yüz ifadesi şu an: {emo}")
    ges = STATE.get("gesture")
    if ges and now - STATE.get("gesture_at", 0) < 15:
        parts.append(f"son el hareketi: {ges}")
    return ("KAMERA: " + "; ".join(parts)) if parts else ""
