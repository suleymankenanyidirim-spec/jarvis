"""Ajan rolleri."""

from __future__ import annotations

from enum import Enum


class AgentRole(str, Enum):
    MODEL = "model"
    ELECTRONICS = "electronics"
    AUDITOR = "auditor"

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def description(self) -> str:
        return _DESCRIPTIONS[self]

    @property
    def needs_vision(self) -> bool:
        """Görüntü girdisi gereken roller (model seçerken uyarı için)."""
        return self is AgentRole.MODEL


_LABELS = {
    AgentRole.MODEL: "Model ajanı",
    AgentRole.ELECTRONICS: "Elektronik ajanı",
    AgentRole.AUDITOR: "Denetçi ajan",
}

_DESCRIPTIONS = {
    AgentRole.MODEL: "3D modelden parça ve mafsal tanıma (görüntü destekli model önerilir)",
    AgentRole.ELECTRONICS: "ESP32 kodundan pin → parça eşlemesi",
    AgentRole.AUDITOR: "Simülasyon sonuçlarından sorun raporu",
}
