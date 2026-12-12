"""ESP32 firmware emülatörü (Espressif QEMU). MVP-0'da boş.

Planlanan: derlenmiş firmware'i (.bin/.elf) Espressif'in QEMU çatalında çalıştırmak,
GPIO ve LEDC/PWM çıkışlarını okuyup simülasyona aktarmak.
"""

from __future__ import annotations

from pathlib import Path

_NOT_YET = "ESP32 emülatörü henüz yok (MVP-0 sonrası)."


class Esp32Emulator:
    def __init__(self, firmware_path: str | Path):
        self.firmware_path = Path(firmware_path)

    def start(self) -> None:
        raise NotImplementedError(_NOT_YET)

    def stop(self) -> None:
        raise NotImplementedError(_NOT_YET)

    def read_gpio(self, pin: int) -> int:
        raise NotImplementedError(_NOT_YET)

    def read_pwm(self, pin: int) -> float:
        """Pin'deki PWM görev oranı (0..1)."""
        raise NotImplementedError(_NOT_YET)


__all__ = ["Esp32Emulator"]
