"""Yüz ifadesinden duygu tahmini — MediaPipe FaceLandmarker "blendshape" puanları.

Blendshape'ler 0..1 arası kas hareketi puanlarıdır (mouthSmileLeft, browInnerUp,
jawOpen...). Buradaki kurallar bunlardan basit, açıklanabilir bir duygu çıkarır.
"Ağlama" gözyaşından değil, ağlamaya özgü yüz ifadesinden (kaşların iç ucu
yukarı, ağız köşeleri aşağı, gözler kısık) tahmin edilir; kesin değildir.
"""

LABELS = {
    "gulme": "GÜLÜYOR",
    "mutlu": "MUTLU",
    "notr": "NÖTR",
    "saskin": "ŞAŞKIN",
    "uzgun": "ÜZGÜN",
    "aglama": "AĞLIYOR",
    "kizgin": "KIZGIN",
}
ORDER = ("gulme", "mutlu", "saskin", "uzgun", "aglama", "kizgin", "notr")


def _avg(bs, *names):
    vals = [float(bs.get(n, 0.0)) for n in names]
    return sum(vals) / len(vals) if vals else 0.0


def features(bs):
    return {
        "smile": _avg(bs, "mouthSmileLeft", "mouthSmileRight"),
        "frown": _avg(bs, "mouthFrownLeft", "mouthFrownRight"),
        "brow_up": float(bs.get("browInnerUp", 0.0)),
        "brow_down": _avg(bs, "browDownLeft", "browDownRight"),
        "jaw": float(bs.get("jawOpen", 0.0)),
        "squint": _avg(bs, "eyeSquintLeft", "eyeSquintRight"),
        "blink": _avg(bs, "eyeBlinkLeft", "eyeBlinkRight"),
        "wide": _avg(bs, "eyeWideLeft", "eyeWideRight"),
        "press": _avg(bs, "mouthPressLeft", "mouthPressRight"),
        "lower_down": _avg(bs, "mouthLowerDownLeft", "mouthLowerDownRight"),
        "sneer": _avg(bs, "noseSneerLeft", "noseSneerRight"),
    }


def _clip(v):
    return max(0.0, min(1.0, v))


def scores(bs):
    """Her duygu için 0..1 puan."""
    f = features(bs)
    no_smile = 1.0 - _clip(f["smile"] * 2.0)
    # Normal (dinlenen) yüzde de biraz kaş/ağız köşesi hareketi olur; ancak eşiği aşan kısım sayılır.
    # (v2.8.1: ilk denemede nötr yüz sık sık "üzgün" okunuyordu.)
    sad_face = (0.6 * _clip((f["frown"] - 0.12) * 3.0) + 0.4 * _clip((f["brow_up"] - 0.25) * 2.5)) * no_smile
    out = {
        "gulme": _clip((f["smile"] - 0.35) * 2.2) * _clip(f["jaw"] * 3.0 + f["squint"] * 1.5),
        "mutlu": _clip((f["smile"] - 0.15) * 2.2),
        "saskin": _clip(f["jaw"] * 1.6 - 0.25) * _clip(f["wide"] * 2.5 + f["brow_up"] * 1.5) * no_smile,
        "uzgun": sad_face,
        "aglama": sad_face * _clip((f["squint"] + f["blink"] * 0.6) * 2.0 - 0.3)
                  * _clip(f["brow_up"] * 2.5 - 0.3),
        "kizgin": _clip(f["brow_down"] * 1.8 - 0.25) * _clip(0.5 + f["press"] * 1.5 + f["sneer"] * 2)
                  * no_smile,
    }
    out["notr"] = _clip(0.55 - max(out.values()))
    return out


def classify(bs):
    """(etiket, puanlar). Boş blendshape → ('notr', ...)."""
    if not bs:
        return "notr", {k: (1.0 if k == "notr" else 0.0) for k in ORDER}
    sc = scores(bs)
    # Gülme, mutlu'nun daha güçlü hali; ağlama da üzgün'ün.
    if sc["gulme"] > 0.35:
        return "gulme", sc
    if sc["aglama"] > 0.30:
        return "aglama", sc
    best = max(ORDER, key=lambda k: sc[k])
    return best, sc


class EmotionSmoother:
    """Puanları üstel ortalama ile yumuşatır, etiket değişince bir kez bildirir."""

    def __init__(self, alpha=0.25, hold=8):
        self.alpha = alpha
        self.hold = hold
        self.avg = None
        self.label = "notr"
        self._cand, self._n = None, 0

    def update(self, bs):
        _, sc = classify(bs)
        if self.avg is None:
            self.avg = dict(sc)
        else:
            for k, v in sc.items():
                self.avg[k] = self.avg.get(k, 0.0) * (1 - self.alpha) + v * self.alpha
        if self.avg["gulme"] > 0.30:
            label = "gulme"
        elif self.avg["aglama"] > 0.25:
            label = "aglama"
        else:
            label = max(ORDER, key=lambda k: self.avg[k])
        if label == self._cand:
            self._n += 1
        else:
            self._cand, self._n = label, 1
        if self._n >= self.hold and label != self.label:
            self.label = label
            return label
        return None
