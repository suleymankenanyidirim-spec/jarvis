"""trimesh ile model yükleme ve OBJ'ye dönüştürme.

Birim varsayımı: STL/OBJ dosyaları milimetre (dilimleyici yazılımların standardı).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import trimesh

SUPPORTED_EXTENSIONS = (".stl", ".obj")
# STEP için ek kütüphane gerekiyor (cascadio / gmsh); sonraki adımda eklenecek.
PLANNED_EXTENSIONS = (".step", ".stp")


class ModelLoadError(Exception):
    """Model dosyası okunamadı."""


class UnsupportedFormatError(ModelLoadError):
    """Dosya biçimi (henüz) desteklenmiyor."""


def load_mesh(path: str | Path) -> trimesh.Trimesh:
    """STL veya OBJ dosyasını tek bir üçgen ağ olarak yükler.

    Çok nesneli OBJ dosyaları tek ağda birleştirilir; parçalar daha sonra
    `split_parts` ile bağlantısına göre yeniden ayrılır.
    """
    path = Path(path)
    ext = path.suffix.lower()
    if ext in PLANNED_EXTENSIONS:
        raise UnsupportedFormatError(
            "STEP desteği henüz yok. Şimdilik modeli STL veya OBJ olarak dışa aktarın."
        )
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(f"Desteklenmeyen dosya biçimi: {ext or '(uzantısız)'}")
    if not path.is_file():
        raise ModelLoadError(f"Dosya bulunamadı: {path}")

    try:
        # process=True: STL'deki tekrar eden köşeleri birleştirir, bu olmadan
        # her üçgen ayrı "parça" sayılırdı.
        mesh = trimesh.load(path, force="mesh", process=True)
    except Exception as exc:  # trimesh çok çeşitli hatalar fırlatabilir
        raise ModelLoadError(f"Model okunamadı: {exc}") from exc

    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ModelLoadError("Dosyada üçgen yüzey bulunamadı.")
    return mesh


def export_obj(meshes: trimesh.Trimesh | Iterable[tuple[str, trimesh.Trimesh]], path: str | Path) -> Path:
    """Tek bir ağı ya da (ad, ağ) çiftlerini OBJ olarak yazar.

    Çiftler verilirse her parça OBJ içinde ayrı nesne (o/g) olarak kalır.
    """
    path = Path(path)
    if path.suffix.lower() != ".obj":
        path = path.with_suffix(".obj")

    if isinstance(meshes, trimesh.Trimesh):
        data = meshes.export(file_type="obj")
    else:
        scene = trimesh.Scene()
        for name, mesh in meshes:
            scene.add_geometry(mesh, geom_name=name, node_name=name)
        if not scene.geometry:
            raise ValueError("Dışa aktarılacak parça yok.")
        data = scene.export(file_type="obj")

    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    return path


def convert_to_obj(src: str | Path, dst: str | Path | None = None) -> Path:
    """STL (veya OBJ) dosyasını OBJ'ye dönüştürür. dst verilmezse yanına yazar."""
    src = Path(src)
    dst = Path(dst) if dst is not None else src.with_suffix(".obj")
    return export_obj(load_mesh(src), dst)
