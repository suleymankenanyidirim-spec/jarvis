"""Geniş kamera modunda elle kontrol edilen 3B hologram nesne (küp, küre, elmas, piramit, halka).

Kontroller (eller normalize görüntü koordinatında, ayna görüntü):
  TEK EL ÇİMDİK (başparmak+işaret) sürükle   → nesneyi taşı
  İKİ EL ÇİMDİK                               → ellerin arası: boyut;
                                                yatay açma: genişlik, dikey açma: yükseklik (şekli ger);
                                                ellerin açısı: döndür (roll)
  AÇIK EL savur                               → nesneyi kendi ekseninde çevir (ataletli)
  ZAFER (V) + yukarı/aşağı                    → yuvarlaklık (köşeli küp ↔ küre ↔ elmas)
  TAMAM (OK)                                  → sonraki şekil
  YUMRUK 1,2 sn                               → sıfırla
Saf numpy: kamera ya da GPU olmadan test edilebilir.
"""
import math

import numpy as np

from vision import gestures as G

SHAPES = ("kup", "kure", "elmas", "piramit", "halka")
SHAPE_LABEL = {"kup": "KÜP", "kure": "KÜRE", "elmas": "ELMAS", "piramit": "PİRAMİT", "halka": "HALKA"}
# süperelipsoid üssü: küçük = köşeli küp, 1 = küre, 2 = elmas (oktahedron)
SHAPE_EXP = {"kup": 0.12, "kure": 1.0, "elmas": 2.0}


# ------------------------------------------------------------------ ağlar
def _spow(v, e):
    return np.sign(v) * np.abs(v) ** e


def superquadric(exp, nu=14, nv=24):
    """(köşeler, kenarlar, üçgenler) — süperelipsoid ızgara ağı."""
    u = np.linspace(-math.pi / 2, math.pi / 2, nu)
    v = np.linspace(-math.pi, math.pi, nv, endpoint=False)
    uu, vv = np.meshgrid(u, v, indexing="ij")
    cu, su, cv, sv = np.cos(uu), np.sin(uu), np.cos(vv), np.sin(vv)
    x = _spow(cu, exp) * _spow(cv, exp)
    y = _spow(su, exp)
    z = _spow(cu, exp) * _spow(sv, exp)
    verts = np.stack([x, y, z], -1).reshape(-1, 3).astype("f4")
    return verts, _grid_topology(nu, nv, wrap_v=True)


def torus(R=0.72, r=0.3, nu=12, nv=28):
    u = np.linspace(0, 2 * math.pi, nu, endpoint=False)
    v = np.linspace(0, 2 * math.pi, nv, endpoint=False)
    uu, vv = np.meshgrid(u, v, indexing="ij")
    x = (R + r * np.cos(uu)) * np.cos(vv)
    z = (R + r * np.cos(uu)) * np.sin(vv)
    y = r * np.sin(uu)
    verts = np.stack([x, y, z], -1).reshape(-1, 3).astype("f4")
    return verts, _grid_topology(nu, nv, wrap_v=True, wrap_u=True)


def pyramid():
    verts = np.array([(-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1), (0, -1.1, 0)], "f4")
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 4), (2, 4), (3, 4)]
    tris = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (0, 2, 1), (0, 3, 2)]
    return verts, (np.array(edges), np.array(tris))


def _grid_topology(nu, nv, wrap_v=True, wrap_u=False):
    idx = lambda i, j: (i % nu) * nv + (j % nv)
    edges, tris = [], []
    for i in range(nu if wrap_u else nu):
        for j in range(nv if wrap_v else nv - 1):
            edges.append((idx(i, j), idx(i, j + 1)))
            if wrap_u or i < nu - 1:
                edges.append((idx(i, j), idx(i + 1, j)))
                a, b, c, d = idx(i, j), idx(i, j + 1), idx(i + 1, j), idx(i + 1, j + 1)
                tris += [(a, c, b), (b, c, d)]
    return np.array(edges), np.array(tris)


def build_mesh(shape, exp=None):
    if shape == "piramit":
        return pyramid()
    if shape == "halka":
        return torus()
    return superquadric(SHAPE_EXP.get(shape, 0.12) if exp is None else exp)


def rot_matrix(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch),
                              math.cos(roll), math.sin(roll))
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], "f4")
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], "f4")
    rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]], "f4")
    return rz @ rx @ ry


# --------------------------------------------------------------- nesne
class HoloObject:
    BASE = 0.16            # yarı boyut (görüntü yüksekliğine göre)
    MIN_S, MAX_S = 0.25, 4.0

    def __init__(self):
        self.reset()
        self._mesh_key = None
        self._mesh = None

    def reset(self):
        self.x, self.y = 0.5, 0.5
        self.scale = 1.0
        self.sx = self.sy = 1.0
        self.yaw, self.pitch, self.roll = 0.6, -0.45, 0.0
        self.vyaw, self.vpitch = 0.35, 0.0
        self.shape = "kup"
        self.exp = SHAPE_EXP["kup"]
        self.grabbed = False
        self.mode = ""          # ekranda gösterilen son eylem
        self._one = None        # tek el sürükleme başlangıcı
        self._two = None        # iki el başlangıcı
        self._palm = None
        self._v_ref = None
        self._fist_since = None

    # ---------------------------------------------------------- girdi
    def next_shape(self):
        i = (SHAPES.index(self.shape) + 1) % len(SHAPES)
        self.shape = SHAPES[i]
        if self.shape in SHAPE_EXP:
            self.exp = SHAPE_EXP[self.shape]
        self.mode = "ŞEKİL: " + SHAPE_LABEL[self.shape]

    def update(self, hands, gestures, dt, now, aspect=4 / 3.0):
        """hands: [21 nokta (x, y) normalize]; gestures: her elin tek-el jesti (ya da None)."""
        dt = min(max(dt, 0.0), 0.1)
        hands = [h for h in hands or [] if h and len(h) >= 21]
        gestures = list(gestures or []) + [None] * len(hands)
        asp = [[(x * aspect, y) for x, y in h] for h in hands]
        pinch = [G.is_pinch(a, 0.32) for a in asp]
        self.grabbed = False

        # Yumruk: sıfırla
        if hands and all(g == "yumruk" for g in gestures[:len(hands)]):
            if self._fist_since is None:
                self._fist_since = now
            if now - self._fist_since > 1.2:
                self.reset()
                self.mode = "SIFIRLANDI"
                self._fist_since = None
            return
        self._fist_since = None

        pts = [((h[G.THUMB[3]][0] + h[G.INDEX[3]][0]) / 2, (h[G.THUMB[3]][1] + h[G.INDEX[3]][1]) / 2)
               for h in hands]

        if len(hands) >= 2 and pinch[0] and pinch[1]:
            (ax, ay), (bx, by) = pts[0], pts[1]
            dx, dy = abs(ax - bx) * aspect, abs(ay - by)
            dist = math.hypot(dx, dy)
            ang = math.atan2(by - ay, (bx - ax) * aspect)
            if self._two is None:
                self._two = dict(dx=dx, dy=dy, dist=dist, ang=ang, scale=self.scale, sx=self.sx,
                                 sy=self.sy, roll=self.roll, cx=(ax + bx) / 2, cy=(ay + by) / 2,
                                 x=self.x, y=self.y)
            t = self._two
            k = 0.12
            self.scale = min(self.MAX_S, max(self.MIN_S, t["scale"] * dist / max(t["dist"], 1e-3)))
            self.sx = min(3.0, max(0.3, t["sx"] * ((dx + k) / (t["dx"] + k)) / (dist / max(t["dist"], 1e-3))))
            self.sy = min(3.0, max(0.3, t["sy"] * ((dy + k) / (t["dy"] + k)) / (dist / max(t["dist"], 1e-3))))
            d_ang = math.atan2(math.sin(ang - t["ang"]), math.cos(ang - t["ang"]))
            self.roll = t["roll"] - d_ang
            self.x = t["x"] + ((ax + bx) / 2 - t["cx"])
            self.y = t["y"] + ((ay + by) / 2 - t["cy"])
            self.vyaw = self.vpitch = 0.0
            self.grabbed = True
            self.mode = "BOYUT / ŞEKİL"
            self._one = None
        else:
            self._two = None
            if hands and pinch[0]:
                px, py = pts[0]
                if self._one is None:
                    self._one = (px, py, self.x, self.y)
                sx0, sy0, ox, oy = self._one
                self.x = min(1.0, max(0.0, ox + (px - sx0)))
                self.y = min(1.0, max(0.0, oy + (py - sy0)))
                self.vyaw *= 0.8
                self.vpitch *= 0.8
                self.grabbed = True
                self.mode = "TAŞI"
            else:
                self._one = None

        # Açık el savurma → dönüş hızı
        g0 = gestures[0] if hands else None
        if hands and g0 == "acik_el" and not self.grabbed:
            c = hands[0][9]
            if self._palm is not None and dt > 0:
                vx = (c[0] - self._palm[0]) / dt
                vy = (c[1] - self._palm[1]) / dt
                self.vyaw = 0.7 * self.vyaw + 0.3 * vx * 4.0
                self.vpitch = 0.7 * self.vpitch + 0.3 * vy * 4.0
                self.mode = "ÇEVİR"
            self._palm = (c[0], c[1])
        else:
            self._palm = None

        # Zafer + dikey hareket → yuvarlaklık
        if hands and g0 == "zafer" and self.shape in SHAPE_EXP:
            yv = hands[0][G.INDEX[3]][1]
            if self._v_ref is not None:
                self.exp = min(2.2, max(0.1, self.exp * math.exp((self._v_ref - yv) * 3.0)))
                self.mode = "YUVARLAKLIK"
            self._v_ref = yv
        else:
            self._v_ref = None

        self.tick(dt)

    def tick(self, dt):
        self.yaw += self.vyaw * dt
        self.pitch += self.vpitch * dt
        damp = math.exp(-0.6 * dt)
        self.vyaw *= damp
        self.vpitch *= damp
        if abs(self.vyaw) < 0.15 and not self.grabbed:
            self.vyaw = 0.15 if self.vyaw >= 0 else -0.15          # hafif kendi kendine döner

    # ----------------------------------------------------------- çizim
    def mesh(self):
        key = (self.shape, round(self.exp, 2) if self.shape in SHAPE_EXP else None)
        if key != self._mesh_key:
            self._mesh = build_mesh(self.shape, self.exp if self.shape in SHAPE_EXP else None)
            self._mesh_key = key
        return self._mesh

    def project(self, rect, cam=3.2):
        """rect = (x, y, w, h) çizim alanı → (2B noktalar, derinlik, kenarlar, üçgenler, ölçekli köşeler)."""
        verts, (edges, tris) = self.mesh()
        rx, ry, rw, rh = rect
        v = verts * np.array([self.sx, self.sy, (self.sx + self.sy) / 2], "f4")
        v = v @ rot_matrix(self.yaw, self.pitch, self.roll).T
        persp = cam / (cam + v[:, 2])
        size = self.BASE * self.scale * rh
        sx = rx + self.x * rw + v[:, 0] * size * persp
        sy = ry + self.y * rh + v[:, 1] * size * persp
        return np.stack([sx, sy], 1), v[:, 2], edges, tris, v
