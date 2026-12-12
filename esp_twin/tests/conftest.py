import os
import sys
from pathlib import Path

import keyring
import numpy as np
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


def make_robot_arm_mesh(gap: float = 0.0) -> trimesh.Trimesh:
    """Silindir taban + üst üste 3 kutu (20x20x100 mm). gap=0 iken yüzeyler temas eder."""
    parts = [trimesh.creation.cylinder(radius=40, height=20)]
    for i in range(3):
        b = trimesh.creation.box(extents=(20, 20, 100))
        b.apply_translation((0, 0, 60 + i * 100 + (i + 1) * gap))
        parts.append(b)
    return trimesh.util.concatenate(parts)


@pytest.fixture
def robot_kol_stl(tmp_path) -> Path:
    path = tmp_path / "robot_kol.stl"
    make_robot_arm_mesh().export(path)
    return path


@pytest.fixture
def robot_kol_bosluklu_stl(tmp_path) -> Path:
    path = tmp_path / "robot_kol_bosluklu.stl"
    make_robot_arm_mesh(gap=0.01).export(path)
    return path


def make_crumbs_mesh(n_small: int = 2999) -> trimesh.Trimesh:
    """2 büyük küre (320 üçgen) + n_small ayrık küçük dörtyüzlü (4 üçgen): toplam 3001 parça."""
    big1 = trimesh.creation.icosphere(subdivisions=2, radius=20)
    big2 = trimesh.creation.icosphere(subdivisions=2, radius=10)
    big2.apply_translation((60, 0, 0))
    tet = trimesh.Trimesh(
        vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        faces=[[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]],
    )
    side = int(np.ceil(n_small ** (1 / 3)))
    idx = np.arange(n_small)
    offsets = np.stack([idx % side, (idx // side) % side, idx // (side * side)], axis=1) * 3.0
    offsets = offsets + np.array([0, 40, 0])
    verts = (tet.vertices[None, :, :] + offsets[:, None, :]).reshape(-1, 3)
    faces = (tet.faces[None, :, :] + (np.arange(n_small) * 4)[:, None, None]).reshape(-1, 3)
    crumbs = trimesh.Trimesh(verts, faces, process=False)
    return trimesh.util.concatenate([big1, big2, crumbs])


@pytest.fixture(scope="session")
def kirintili_stl(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("kirinti") / "kirintili_3001.stl"
    make_crumbs_mesh().export(path)
    return path


@pytest.fixture
def metre_kutu_stl(tmp_path) -> Path:
    """Metre cinsinden çizilmiş 20x30x50 mm kutu (en büyük boyut 0.05 < 1)."""
    path = tmp_path / "metre_kutu.stl"
    trimesh.creation.box(extents=(0.02, 0.03, 0.05)).export(path)
    return path


@pytest.fixture
def plaka_ve_kupler_stl(tmp_path) -> Path:
    """1 adet 50x50x5 mm plaka (12 üçgen) + 3000 adet 0.5 mm küp (12'şer üçgen)."""
    plate = trimesh.creation.box(extents=(50, 50, 5))
    cube = trimesh.creation.box(extents=(0.5, 0.5, 0.5))
    n, side = 3000, 15
    idx = np.arange(n)
    offsets = np.stack([idx % side, (idx // side) % side, idx // (side * side)], axis=1) * 1.0
    offsets = offsets + np.array([30, 0, 0])
    verts = (cube.vertices[None] + offsets[:, None, :]).reshape(-1, 3)
    faces = (cube.faces[None] + (idx * len(cube.vertices))[:, None, None]).reshape(-1, 3)
    cubes = trimesh.Trimesh(verts, faces, process=False)
    path = tmp_path / "plaka_ve_kupler.stl"
    trimesh.util.concatenate([plate, cubes]).export(path)
    return path
