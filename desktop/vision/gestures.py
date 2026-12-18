"""El jesti sınıflandırma — saf Python, kameradan bağımsız test edilebilir.

Girdi: MediaPipe'ın 21 el noktası, (x, y) çiftleri. x en-boy oranıyla
düzeltilmiş olmalı (x * genişlik/yükseklik) ki mesafeler iki eksende eşit olsun.

Nokta sırası: 0 bilek · 1-4 başparmak · 5-8 işaret · 9-12 orta · 13-16 yüzük · 17-20 serçe
(her parmakta: kök, orta eklem, üst eklem, uç)

Tek el:  yumruk, acik_el, isaret, zafer, kurt, rock, tamam, bas_parmak
İki el:  kalp, kare
"""
import math

WRIST = 0
THUMB = (1, 2, 3, 4)
INDEX = (5, 6, 7, 8)
MIDDLE = (9, 10, 11, 12)
RING = (13, 14, 15, 16)
PINKY = (17, 18, 19, 20)

LABELS = {
    "yumruk": "YUMRUK",
    "acik_el": "AÇIK EL",
    "isaret": "İŞARET",
    "zafer": "ZAFER",
    "kurt": "BOZKURT",
    "rock": "ROCK",
    "tamam": "TAMAM",
    "bas_parmak": "BEĞENDİM",
    "kalp": "KALP",
    "kare": "KARE · KONTROL",
}


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def palm_size(p):
    """Bilek → orta parmak kökü; ölçek bağımsız eşikler için."""
    return max(dist(p[WRIST], p[MIDDLE[0]]), 1e-6)


def finger_extended(p, finger):
    """Parmak ucu bilekten orta ekleme göre belirgin uzaktaysa açık sayılır."""
    _, pip, _, tip = finger
    return dist(p[WRIST], p[tip]) > dist(p[WRIST], p[pip]) * 1.15


def thumb_extended(p):
    s = palm_size(p)
    return dist(p[THUMB[3]], p[INDEX[0]]) > 0.55 * s and \
        dist(p[THUMB[3]], p[PINKY[0]]) > dist(p[THUMB[1]], p[PINKY[0]]) * 1.05


def finger_states(p):
    return {
        "thumb": thumb_extended(p),
        "index": finger_extended(p, INDEX),
        "middle": finger_extended(p, MIDDLE),
        "ring": finger_extended(p, RING),
        "pinky": finger_extended(p, PINKY),
    }


def is_pinch(p, ratio=0.28):
    return dist(p[THUMB[3]], p[INDEX[3]]) < ratio * palm_size(p)


def is_l_shape(p):
    """Başparmak + işaret açık, diğerleri kapalı: kare çerçevenin bir köşesi."""
    f = finger_states(p)
    if not (f["index"] and f["thumb"]) or f["middle"] or f["ring"]:
        return False
    # Başparmakla işaret parmağı arasında belirgin açı olmalı (çimdik değil).
    return dist(p[THUMB[3]], p[INDEX[3]]) > 0.8 * palm_size(p)


def classify_hand(p):
    """Tek elin jesti ya da None."""
    if not p or len(p) < 21:
        return None
    s = palm_size(p)
    f = finger_states(p)
    up = [f["index"], f["middle"], f["ring"], f["pinky"]]
    n_up = sum(up)

    # TAMAM: başparmak + işaret ucu birleşik, diğer üç parmak açık.
    if dist(p[THUMB[3]], p[INDEX[3]]) < 0.30 * s and f["middle"] and f["ring"] and f["pinky"]:
        return "tamam"
    # BOZKURT: işaret + serçe dik, orta + yüzük başparmakla birleşik (kurt başı).
    if f["index"] and f["pinky"] and not f["middle"] and not f["ring"]:
        snout = min(dist(p[THUMB[3]], p[MIDDLE[3]]), dist(p[THUMB[3]], p[RING[3]]))
        return "kurt" if snout < 0.45 * s else "rock"
    if n_up == 0:
        thumb_up = f["thumb"] and p[THUMB[3]][1] < p[INDEX[0]][1] - 0.35 * s \
            and p[THUMB[3]][1] < p[WRIST][1] - 0.5 * s
        return "bas_parmak" if thumb_up else "yumruk"
    if n_up == 4 and f["thumb"]:
        return "acik_el"
    if f["index"] and f["middle"] and not f["ring"] and not f["pinky"]:
        return "zafer"
    if f["index"] and n_up == 1:
        return "isaret"
    return None


def classify_two(a, b):
    """İki elin birlikte yaptığı jest (kalp / kare) ya da None."""
    if not a or not b or len(a) < 21 or len(b) < 21:
        return None
    s = (palm_size(a) + palm_size(b)) / 2
    ia, ib = a[INDEX[3]], b[INDEX[3]]
    ta, tb = a[THUMB[3]], b[THUMB[3]]

    # KALP: iki işaret ucu üstte birleşik, iki başparmak ucu altta birleşik.
    if dist(ia, ib) < 0.55 * s and dist(ta, tb) < 0.55 * s:
        top_y = (ia[1] + ib[1]) / 2
        bottom_y = (ta[1] + tb[1]) / 2
        if bottom_y - top_y > 0.45 * s:
            return "kalp"

    # KARE: iki el de "L" yapıyor ve eller yatayda belirgin ayrık (çerçeve).
    if is_l_shape(a) and is_l_shape(b):
        ca, cb = a[INDEX[0]], b[INDEX[0]]
        if abs(ca[0] - cb[0]) > 1.2 * s:
            return "kare"
    return None


def classify(hands):
    """hands: [noktalar, ...] → (jest, kaynak). İki el jesti tek elden önceliklidir."""
    hands = [h for h in hands or [] if h and len(h) >= 21]
    if len(hands) >= 2:
        two = classify_two(hands[0], hands[1])
        if two:
            return two, "iki"
    for h in hands:
        g = classify_hand(h)
        if g:
            return g, "tek"
    return None, None


class Stabilizer:
    """Titremeyi önler: aynı jest `hold` kare boyunca görülünce bir kez olay üretir."""

    def __init__(self, hold=5, cooldown=1.2):
        self.hold = hold
        self.cooldown = cooldown
        self.candidate = None
        self.count = 0
        self.current = None
        self.last_fire = {}

    def update(self, label, now):
        """Yeni kararlı jest başladıysa onu, değilse None döndürür."""
        if label == self.candidate:
            self.count += 1
        else:
            self.candidate, self.count = label, 1
        if self.count < self.hold or label == self.current:
            return None
        self.current = label
        if label is None:
            return None
        if now - self.last_fire.get(label, -1e9) < self.cooldown:
            return None
        self.last_fire[label] = now
        return label
