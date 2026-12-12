"""Hata 1: temas eden parçalar kırıntılara bölünmemeli."""

import time

import pytest
import trimesh

from esp_twin.core.model_loader import load_mesh, split_parts


def _check_robot(parts):
    assert len(parts) == 4
    assert all(p.is_watertight for p in parts)
    boxes = [p for p in parts if p.face_count == 12]
    assert len(boxes) == 3
    for b in boxes:
        assert b.volume_cm3 == pytest.approx(40.0)
        assert b.extents_mm == pytest.approx((20, 20, 100))


def test_touching_parts_stay_whole(robot_kol_stl):
    mesh = load_mesh(robot_kol_stl)
    # Ön koşul: temas yüzeyinde 4 yüzün paylaştığı kenarlar gerçekten var
    counts = trimesh.grouping.group_rows(mesh.edges_sorted, require_count=4)
    assert len(counts) > 0
    _check_robot(split_parts(mesh))


def test_parts_with_tiny_gap(robot_kol_bosluklu_stl):
    _check_robot(split_parts(load_mesh(robot_kol_bosluklu_stl)))


def test_two_boxes_sharing_a_face_exactly():
    a = trimesh.creation.box(extents=(10, 10, 10))
    b = trimesh.creation.box(extents=(10, 10, 10))
    b.apply_translation((10, 0, 0))  # tam olarak aynı yüzü paylaşır
    mesh = trimesh.Trimesh(*_merged(trimesh.util.concatenate([a, b])))
    parts = split_parts(mesh)
    assert len(parts) == 2
    assert all(p.is_watertight and p.volume_cm3 == pytest.approx(1.0) for p in parts)


def test_two_boxes_touching_on_an_edge():
    a = trimesh.creation.box(extents=(10, 10, 10))
    b = trimesh.creation.box(extents=(10, 10, 10))
    b.apply_translation((10, 10, 0))  # yalnızca bir kenar ortak
    mesh = trimesh.Trimesh(*_merged(trimesh.util.concatenate([a, b])))
    parts = split_parts(mesh)
    assert len(parts) == 2 and all(p.is_watertight for p in parts)


def test_split_is_fast_for_many_parts(kirintili_stl):
    mesh = load_mesh(kirintili_stl)
    t0 = time.perf_counter()
    parts = split_parts(mesh)
    assert len(parts) == 3001
    assert time.perf_counter() - t0 < 1.5


def _merged(mesh):
    m = mesh.copy()
    m.merge_vertices()
    return m.vertices, m.faces
