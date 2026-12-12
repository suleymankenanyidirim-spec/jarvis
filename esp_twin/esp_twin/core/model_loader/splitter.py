"""Birbirine bağlı olmayan parçaları ayırma.

Neden mesh.split değil: STL'de köşeler birleştirildiğinde, birbirine temas eden iki
parçanın temas yüzeyindeki kenarları 4 (ya da daha fazla) üçgen paylaşır. Basit
bağlantı aramasında bu kenarlar parçaları birbirine yapıştırır, onarım ise kırıntılar
üretir. Burada her kenar etrafındaki üçgenler açılarına göre sıralanır ve her üçgen,
malzemenin bulunduğu taraftaki komşusuyla eşleştirilir (radyal kenar eşleştirme).
Böylece temas eden kapalı parçalar ayrı kabuklar olarak kalır.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import trimesh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


@dataclass
class Part:
    """Modeldeki tek bir fiziksel parça (kapalı kabuk ya da bağlı yüzey grubu)."""

    index: int
    name: str
    mesh: trimesh.Trimesh

    @property
    def face_count(self) -> int:
        return int(len(self.mesh.faces))

    @property
    def is_watertight(self) -> bool:
        return bool(self.mesh.is_watertight)

    @property
    def volume_cm3(self) -> float | None:
        """Hacim (cm³, birim mm varsayılır). Kapalı olmayan ağda güvenilmez, None döner."""
        if not self.is_watertight:
            return None
        return abs(float(self.mesh.volume)) / 1000.0

    @property
    def extents_mm(self) -> tuple[float, float, float]:
        x, y, z = (float(v) for v in self.mesh.extents)
        return (x, y, z)

    @property
    def center(self) -> np.ndarray:
        return self.mesh.bounds.mean(axis=0)


class SplitCancelled(Exception):
    """Ayırma işlemi kullanıcı tarafından iptal edildi."""


def face_shells(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Her üçgen için kabuk (parça) numarası döner."""
    n_faces = len(faces)
    if n_faces == 0:
        return np.zeros(0, dtype=np.int64)

    # Yönlü yarım kenarlar: üçgen f için (a→b), (b→c), (c→a)
    half = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    half_face = np.repeat(np.arange(n_faces), 3)
    third = faces[:, [2, 0, 1]].reshape(-1)  # her yarım kenarın karşısındaki köşe
    key = np.sort(half, axis=1)
    forward = half[:, 0] == key[:, 0]  # yarım kenar, sıralı kenarla aynı yönde mi

    order = np.lexsort((key[:, 1], key[:, 0]))
    ks = key[order]
    boundaries = np.flatnonzero(np.any(ks[1:] != ks[:-1], axis=1)) + 1
    starts = np.concatenate(([0], boundaries))
    sizes = np.diff(np.concatenate((starts, [len(ks)])))

    pairs_a: list[np.ndarray] = []
    pairs_b: list[np.ndarray] = []

    # Normal (manifold) kenarlar: tam iki üçgen, hızlı yol
    two = starts[sizes == 2]
    pairs_a.append(half_face[order[two]])
    pairs_b.append(half_face[order[two + 1]])

    # Üçten fazla üçgen paylaşan kenarlar: radyal eşleştirme (az sayıda, döngü yeterli)
    normals = _face_normals(vertices, faces)
    for s, k in zip(starts[sizes > 2], sizes[sizes > 2]):
        idx = order[s : s + k]
        a, b = _radial_pairs(vertices, key[idx[0]], half_face[idx], third[idx], forward[idx], normals)
        pairs_a.append(a)
        pairs_b.append(b)

    rows = np.concatenate(pairs_a)
    cols = np.concatenate(pairs_b)
    graph = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(n_faces, n_faces))
    _, labels = connected_components(graph, directed=False)
    return labels


def _face_normals(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    tri = vertices[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(length > 0, length, 1.0)


def _radial_pairs(vertices, edge, face_ids, third, forward, normals):
    """Bir kenar etrafındaki üçgenleri açıya göre sıralayıp malzeme tarafındaki komşuyla eşler."""
    p0, p1 = vertices[edge[0]], vertices[edge[1]]
    axis = p1 - p0
    axis = axis / (np.linalg.norm(axis) or 1.0)
    w = vertices[third] - p0
    w = w - np.outer(w @ axis, axis)  # kenara dik bileşen
    ref = w[0] / (np.linalg.norm(w[0]) or 1.0)
    ref2 = np.cross(axis, ref)
    angle = np.round(np.arctan2(w @ ref2, w @ ref), 9)

    # Açı artış yönündeki teğet; normal bu yöne bakıyorsa malzeme azalan açı tarafındadır.
    tangent = np.cross(axis, w)
    normal_up = np.einsum("ij,ij->i", normals[face_ids], tangent) > 0
    # Aynı açıdaki (çakışık) üçgenlerde, normali artan yöne bakan önce gelir; aradaki
    # sıfır kalınlıklı boşluk böylece "dışarı" sayılır.
    srt = np.lexsort((~normal_up, angle))
    k = len(srt)
    pos = np.arange(k)
    partner = np.where(normal_up[srt], (pos - 1) % k, (pos + 1) % k)
    return face_ids[srt], face_ids[srt[partner]]


def _sort_value(mesh: trimesh.Trimesh) -> float:
    vol = abs(float(mesh.volume)) if len(mesh.faces) else 0.0
    return vol if vol > 0 else float(np.prod(mesh.extents))


def split_parts(
    mesh: trimesh.Trimesh,
    min_faces: int = 1,
    cancelled: Callable[[], bool] | None = None,
) -> list[Part]:
    """Ağı parçalara (kabuklara) ayırır.

    Temas eden kapalı parçalar ayrı kalır. Büyükten küçüğe sıralanır ve "Parça 1",
    "Parça 2" ... diye adlandırılır. `min_faces` altındaki kırıntılar atılır.
    `cancelled` verilirse aralarda çağrılır; True dönerse SplitCancelled fırlatılır.
    """

    def check() -> None:
        if cancelled is not None and cancelled():
            raise SplitCancelled()

    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    labels = face_shells(vertices, faces)
    check()

    order = np.argsort(labels, kind="stable")
    counts = np.bincount(labels)
    groups = np.split(order, np.cumsum(counts)[:-1])

    pieces: list[trimesh.Trimesh] = []
    for i, face_idx in enumerate(groups):
        if len(face_idx) < min_faces:
            continue
        if i % 500 == 0:
            check()
        sub = faces[face_idx]
        used, inverse = np.unique(sub, return_inverse=True)
        pieces.append(
            trimesh.Trimesh(vertices[used], inverse.reshape(-1, 3), process=False, validate=False)
        )
    check()
    pieces.sort(key=_sort_value, reverse=True)
    return [Part(index=i, name=f"Parça {i + 1}", mesh=p) for i, p in enumerate(pieces)]
