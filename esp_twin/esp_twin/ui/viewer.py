"""PyVista tabanlı 3D görünüm.

Tüm parçalar TEK bir ağda ve tek aktörde çizilir; her üçgenin parçası "part_id"
hücre verisinde tutulur. Renk, vurgu ve gizleme bu dizi üzerinden yapılır. Binlerce
parçalı modellerde parça başına aktör kullanmak arayüzü dakikalarca donduruyordu.
"""

from __future__ import annotations

import logging
import os
from typing import Iterable

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from esp_twin.core.model_loader import Part

log = logging.getLogger(__name__)

# Birbirinden kolay ayırt edilen renkler (parça sayısı aşarsa başa döner)
PALETTE = (
    "#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2",
    "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#bab0ac",
)
HIGHLIGHT_COLOR = "#ffd400"
DIMMED_ALPHA = 64  # vurgu sırasında diğer parçalar (0..255)


def part_color(index: int) -> str:
    return PALETTE[index % len(PALETTE)]


def _rgb255(hex_color: str) -> np.ndarray:
    h = hex_color.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.uint8)


_PALETTE_RGB = np.stack([_rgb255(c) for c in PALETTE])


class _Disabled(RuntimeError):
    pass


class ModelViewer(QWidget):
    """Parçaları ayrı renklerde tek aktörle gösterir; seçili parçaları vurgular."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plotter = None
        self.polydata = None  # görüntülenen (görünür hücreler) ağ
        self._actor = None
        self._faces = np.zeros((0, 3), dtype=np.int64)
        self._part_id = np.zeros(0, dtype=np.int64)
        self._visible = np.zeros(0, dtype=bool)  # parça başına
        self._selected: list[int] | None = None
        try:
            if os.environ.get("ESP_TWIN_NO_3D") == "1":
                raise _Disabled("ESP_TWIN_NO_3D=1 ile kapatıldı")
            from pyvistaqt import QtInteractor

            self.plotter = QtInteractor(self)
            self.plotter.set_background("#20242b", top="#3a4150")
            self.plotter.add_axes()
            layout.addWidget(self.plotter.interactor)
        except Exception as exc:  # OpenGL yoksa uygulama yine açılsın
            if isinstance(exc, _Disabled):
                log.info("3D görünüm kapalı: %s", exc)
            else:
                log.exception("3D görünüm başlatılamadı")
            label = QLabel(f"3D görünüm başlatılamadı:\n{exc}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)

    @property
    def available(self) -> bool:
        return self.plotter is not None

    def actor_count(self) -> int:
        return 1 if self._actor is not None else 0

    # ----------------------------------------------------------------- yükleme
    def show_parts(self, parts: list[Part]) -> None:
        self.clear()
        if not parts:
            return
        verts, faces, ids, offset = [], [], [], 0
        for part in parts:
            v = np.asarray(part.mesh.vertices)
            f = np.asarray(part.mesh.faces)
            verts.append(v)
            faces.append(f + offset)
            ids.append(np.full(len(f), part.index, dtype=np.int64))
            offset += len(v)
        self._vertices = np.concatenate(verts)
        self._faces = np.concatenate(faces)
        self._part_id = np.concatenate(ids)
        n_parts = max(p.index for p in parts) + 1
        self._visible = np.ones(n_parts, dtype=bool)
        if not self.plotter:
            return
        import pyvista as pv

        self.polydata = pv.PolyData()
        self.polydata.points = self._vertices
        self._update_geometry()
        self._actor = self.plotter.add_mesh(
            self.polydata,
            scalars="colors",
            rgba=True,
            smooth_shading=False,
            show_edges=False,
            name="model",
            reset_camera=False,
        )
        self.plotter.reset_camera()
        self.plotter.render()

    def clear(self) -> None:
        self._selected = None
        self._faces = np.zeros((0, 3), dtype=np.int64)
        self._part_id = np.zeros(0, dtype=np.int64)
        self._visible = np.zeros(0, dtype=bool)
        if self.plotter and self._actor is not None:
            self.plotter.remove_actor(self._actor, render=False)
            self.plotter.render()
        self._actor = None
        self.polydata = None

    # ------------------------------------------------------------ renk/gizleme
    def _colors_for(self, part_ids: np.ndarray) -> np.ndarray:
        rgba = np.empty((len(part_ids), 4), dtype=np.uint8)
        rgba[:, :3] = _PALETTE_RGB[part_ids % len(PALETTE)]
        rgba[:, 3] = 255
        if self._selected is not None:
            sel = np.isin(part_ids, self._selected)
            rgba[sel, :3] = _rgb255(HIGHLIGHT_COLOR)
            rgba[~sel, 3] = DIMMED_ALPHA
        return rgba

    def _update_geometry(self) -> None:
        if self.polydata is None:
            return
        mask = self._visible[self._part_id]
        faces = self._faces[mask]
        ids = self._part_id[mask]
        cells = np.empty((len(faces), 4), dtype=np.int64)
        cells[:, 0] = 3
        cells[:, 1:] = faces
        self.polydata.faces = cells.ravel()
        self.polydata.cell_data["part_id"] = ids
        self.polydata.cell_data["colors"] = self._colors_for(ids)
        self.polydata.Modified()

    def _update_colors(self) -> None:
        if self.polydata is None:
            return
        ids = np.asarray(self.polydata.cell_data["part_id"])
        self.polydata.cell_data["colors"] = self._colors_for(ids)
        self.polydata.Modified()

    def set_parts_visible(self, indices: Iterable[int], visible: bool) -> None:
        idx = np.fromiter(indices, dtype=np.int64)
        if len(self._visible) == 0 or len(idx) == 0:
            return
        self._visible[idx] = bool(visible)
        self._update_geometry()
        if self.plotter:
            self.plotter.render()

    def set_part_visible(self, index: int, visible: bool) -> None:
        self.set_parts_visible([index], visible)

    def is_part_visible(self, index: int) -> bool:
        return bool(index < len(self._visible) and self._visible[index])

    def highlight_parts(self, indices: Iterable[int] | None) -> None:
        """Seçili parçaları sarıya boyar, diğerlerini yarı saydam yapar. None: vurguyu kaldır."""
        self._selected = None if indices is None else [int(i) for i in indices]
        self._update_colors()
        if self.plotter:
            self.plotter.render()

    def highlight_part(self, index: int | None) -> None:
        self.highlight_parts(None if index is None else [index])

    def close_viewer(self) -> None:
        if self.plotter:
            self.plotter.close()
            self.plotter = None
