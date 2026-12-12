"""Simülasyon. İki mod: teori (kinematik) ve fizik (MuJoCo). MVP-0'da boş."""

from .physics import PhysicsSimulator
from .theory import TheorySimulator

__all__ = ["PhysicsSimulator", "TheorySimulator"]
