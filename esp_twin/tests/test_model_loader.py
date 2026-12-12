import pytest
import trimesh

from esp_twin.core.model_loader import (
    ModelLoadError,
    UnsupportedFormatError,
    convert_to_obj,
    export_obj,
    load_mesh,
    split_parts,
)


def test_stl_loads_with_merged_vertices(two_box_stl):
    mesh = load_mesh(two_box_stl)
    assert len(mesh.faces) == 24
    # STL her üçgeni ayrı köşelerle yazar; birleştirilmezse 72 köşe olurdu
    assert len(mesh.vertices) == 16


def test_split_finds_two_parts_sorted_by_volume(two_box_stl):
    parts = split_parts(load_mesh(two_box_stl))
    assert [p.name for p in parts] == ["Parça 1", "Parça 2"]
    assert parts[0].volume_cm3 == pytest.approx(8.0)  # 20 mm küp
    assert parts[1].volume_cm3 == pytest.approx(1.0)  # 10 mm küp
    assert parts[0].extents_mm == pytest.approx((20, 20, 20))
    assert all(p.is_watertight and p.face_count == 12 for p in parts)


def test_single_body_is_one_part():
    parts = split_parts(trimesh.creation.icosphere())
    assert len(parts) == 1


def test_open_mesh_has_no_volume():
    box = trimesh.creation.box(extents=(1, 1, 1))
    open_box = trimesh.Trimesh(box.vertices, box.faces[:-2])
    (part,) = split_parts(open_box)
    assert not part.is_watertight
    assert part.volume_cm3 is None


def test_convert_stl_to_obj_roundtrip(two_box_stl):
    out = convert_to_obj(two_box_stl)
    assert out.suffix == ".obj" and out.exists()
    assert len(split_parts(load_mesh(out))) == 2


def test_export_parts_as_named_objects(two_box_stl, tmp_path):
    parts = split_parts(load_mesh(two_box_stl))
    out = export_obj([(p.name.replace(" ", "_"), p.mesh) for p in parts], tmp_path / "parcalar")
    assert out.name == "parcalar.obj"
    text = out.read_text(encoding="utf-8")
    assert "Parça_1" in text and "Parça_2" in text
    # Her parça OBJ içinde ayrı nesne ("o" satırı) olarak durur
    assert [ln for ln in text.splitlines() if ln.startswith("o ")] == ["o Parça_1", "o Parça_2"]


def test_step_is_reported_as_not_yet_supported(tmp_path):
    path = tmp_path / "model.step"
    path.write_text("ISO-10303-21;")
    with pytest.raises(UnsupportedFormatError, match="STEP"):
        load_mesh(path)


def test_unknown_extension_and_missing_file(tmp_path):
    with pytest.raises(UnsupportedFormatError):
        load_mesh(tmp_path / "model.3mf")
    with pytest.raises(ModelLoadError):
        load_mesh(tmp_path / "yok.stl")


def test_garbage_stl_raises_model_load_error(tmp_path):
    path = tmp_path / "bozuk.stl"
    path.write_bytes(b"\x00" * 10)
    with pytest.raises(ModelLoadError):
        load_mesh(path)
