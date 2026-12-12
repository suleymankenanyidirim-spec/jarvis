import os
import sys
from pathlib import Path

import keyring
import pytest
import trimesh
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Ekran yoksa Qt'yi ekransız çalıştır (3D görünüm için xvfb-run önerilir)
if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY") and sys.platform.startswith("linux"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("ESP_TWIN_NO_3D", "1")


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service, username):
        return self.store.get((service, username))

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def delete_password(self, service, username):
        if (service, username) not in self.store:
            raise PasswordDeleteError("yok")
        del self.store[(service, username)]


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


def make_two_box_mesh() -> trimesh.Trimesh:
    """Birbirine değmeyen iki kutu: 20x20x20 mm ve 10x10x10 mm."""
    big = trimesh.creation.box(extents=(20, 20, 20))
    small = trimesh.creation.box(extents=(10, 10, 10))
    small.apply_translation((40, 0, 0))
    return trimesh.util.concatenate([big, small])


@pytest.fixture
def two_box_stl(tmp_path) -> Path:
    path = tmp_path / "iki_kutu.stl"
    make_two_box_mesh().export(path)
    return path
