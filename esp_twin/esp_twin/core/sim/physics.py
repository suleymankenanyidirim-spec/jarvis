"""Fizik modu (MuJoCo): ağırlık, tork, sürtünme. MVP-0'da boş.

Parça kütlesi filament yoğunluğu ve dolgu oranından hesaplanacak.
"""

from __future__ import annotations

_NOT_YET = "Fizik modu (MuJoCo) henüz yok (MVP-0 sonrası)."


class PhysicsSimulator:
    def load(self, parts, joints, materials) -> None:
        raise NotImplementedError(_NOT_YET)

    def step(self, dt: float) -> None:
        raise NotImplementedError(_NOT_YET)
