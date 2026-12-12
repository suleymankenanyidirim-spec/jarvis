"""API anahtarlarının işletim sistemi anahtar zincirinde (keyring) saklanması.

Windows: Kimlik Bilgileri Yöneticisi, macOS: Anahtar Zinciri, Linux: Secret Service.
Anahtarlar hiçbir zaman ayar dosyasına yazılmaz.
"""

from __future__ import annotations

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE_NAME = "esp-twin"


class KeyStoreError(Exception):
    """Anahtar zincirine erişilemedi."""


class KeyStore:
    def __init__(self, service: str = SERVICE_NAME):
        self.service = service

    @staticmethod
    def backend_name() -> str:
        return type(keyring.get_keyring()).__name__

    def is_available(self) -> bool:
        """Kullanılabilir (kalıcı) bir keyring arka ucu var mı?"""
        try:
            backend = keyring.get_keyring()
        except Exception:
            return False
        return type(backend).__module__ not in ("keyring.backends.fail", "keyring.backends.null")

    def get_key(self, provider_id: str) -> str | None:
        try:
            return keyring.get_password(self.service, provider_id) or None
        except KeyringError:
            return None

    def has_key(self, provider_id: str) -> bool:
        return self.get_key(provider_id) is not None

    def set_key(self, provider_id: str, key: str) -> None:
        key = key.strip()
        if not key:
            raise ValueError("Boş anahtar kaydedilemez.")
        try:
            keyring.set_password(self.service, provider_id, key)
        except KeyringError as exc:
            raise KeyStoreError(f"Anahtar zincirine yazılamadı: {exc}") from exc

    def delete_key(self, provider_id: str) -> None:
        try:
            keyring.delete_password(self.service, provider_id)
        except PasswordDeleteError:
            pass  # zaten yok
        except KeyringError as exc:
            raise KeyStoreError(f"Anahtar silinemedi: {exc}") from exc
