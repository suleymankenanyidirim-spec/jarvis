"""Teori modu: kinematik, çarpışma ve açı sınırı denetimi. MVP-0'da boş."""

from __future__ import annotations

_NOT_YET = "Teori modu simülasyonu henüz yok (MVP-0 sonrası)."


class TheorySimulator:
    def load(self, parts, joints) -> None:
        raise NotImplementedError(_NOT_YET)

    def step(self, servo_angles: dict[str, float]) -> None:
        raise NotImplementedError(_NOT_YET)

    def check_collisions(self) -> list:
        raise NotImplementedError(_NOT_YET)
