"""Birbirine bağlı olmayan parçaları ayırma."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh


@dataclass
class Part:
    """Modeldeki tek bir fiziksel parça (bağlı yüzey grubu)."""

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


def _sort_key(mesh: trimesh.Trimesh) -> float:
    # Kapalı parçalarda hacim, diğerlerinde sınır kutusu hacmi; büyükten küçüğe.
    if mesh.is_watertight:
        return abs(float(mesh.volume))
    return float(np.prod(mesh.extents))


def split_parts(mesh: trimesh.Trimesh, min_faces: int = 1) -> list[Part]:
    """Ağı, yüzeyleri birbirine bağlı olmayan parçalara ayırır.

    Aynı köşe/kenarı paylaşmayan her yüzey grubu ayrı parçadır. Büyükten küçüğe
    sıralanır ve "Parça 1", "Parça 2" ... diye adlandırılır. `min_faces`
    altındaki kırıntı parçalar atılır.
    """
    # repair=False: delikleri sessizce doldurmasın, model olduğu gibi kalsın
    pieces = mesh.split(only_watertight=False, repair=False)
    if len(pieces) == 0:
        pieces = [mesh]
    pieces = [p for p in pieces if len(p.faces) >= min_faces]
    pieces.sort(key=_sort_key, reverse=True)
    return [Part(index=i, name=f"Parça {i + 1}", mesh=p) for i, p in enumerate(pieces)]
