"""Tüm vücut (MediaPipe Pose, 33 nokta) — duruş tanıma, saf Python.

Girdi: [(x, y, görünürlük), ...] 33 nokta; x en-boy oranıyla düzeltilmiş olmalı.
Önemli noktalar: 0 burun · 11/12 omuz · 13/14 dirsek · 15/16 bilek · 23/24 kalça · 25/26 diz · 27/28 ayak bileği
"""
import math

NOSE, L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 0, 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 23, 24, 25, 26, 27, 28

POSE_BONES = ((11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24),
              (23, 25), (25, 27), (24, 26), (26, 28), (27, 31), (28, 32), (27, 29), (28, 30),
              (15, 17), (15, 19), (16, 18), (16, 20), (0, 2), (0, 5), (2, 7), (5, 8), (9, 10))

LABELS = {
    "kollar_yukari": "KOLLAR YUKARIDA",
    "tek_kol_yukari": "EL KALDIRDI",
    "t_poz": "T-POZ",
    "eller_belde": "ELLER BELDE",
    "egiliyor": "EĞİLİYOR",
    "ayakta": "AYAKTA",
}


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _vis(p, i, thr=0.5):
    return len(p[i]) < 3 or p[i][2] >= thr


def classify_pose(p):
    """Duruş etiketi ya da None (omuzlar görünmüyorsa)."""
    if not p or len(p) < 29 or not (_vis(p, L_SH) and _vis(p, R_SH)):
        return None
    sw = max(_d(p[L_SH], p[R_SH]), 1e-6)            # omuz genişliği = ölçek
    sh_y = (p[L_SH][1] + p[R_SH][1]) / 2
    head_y = p[NOSE][1] if _vis(p, NOSE) else sh_y - 0.8 * sw
    wr = [(i, sh) for i, sh in ((L_WR, L_SH), (R_WR, R_SH)) if _vis(p, i)]
    up = [i for i, _ in wr if p[i][1] < head_y]

    if len(up) == 2:
        return "kollar_yukari"
    if len(wr) == 2 and all(abs(p[i][1] - p[s][1]) < 0.45 * sw and _d(p[i], p[s]) > 1.3 * sw
                            for i, s in wr):
        return "t_poz"
    if len(up) == 1:
        return "tek_kol_yukari"
    hips_ok = _vis(p, L_HIP) and _vis(p, R_HIP)
    if hips_ok and len(wr) == 2:
        if _d(p[L_WR], p[L_HIP]) < 0.55 * sw and _d(p[R_WR], p[R_HIP]) < 0.55 * sw:
            return "eller_belde"
    if hips_ok:
        sx = (p[L_SH][0] + p[R_SH][0]) / 2
        hx = (p[L_HIP][0] + p[R_HIP][0]) / 2
        if abs(sx - hx) > 0.55 * sw:
            return "egiliyor"
        if _vis(p, L_KN) and _vis(p, R_KN):
            return "ayakta"
    return None
