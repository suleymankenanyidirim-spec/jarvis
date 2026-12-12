"""PyVista tabanlı 3D görünüm."""

from __future__ import annotations

import logging
import os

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


def part_color(index: int) -> str:
    return PALETTE[index % len(PALETTE)]


class ModelViewer(QWidget):
    """Parçaları ayrı renklerde gösterir; seçili parçayı vurgular."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._actors: dict[int, object] = {}
        self._parts: list[Part] = []
        self._selected: int | None = None
        self.plotter = None
        try:
            if os.environ.get("ESP_TWIN_NO_3D") == "1":
                raise RuntimeError("ESP_TWIN_NO_3D=1 ile kapatıldı")
            from pyvistaqt import QtInteractor

            self.plotter = QtInteractor(self)
            self.plotter.set_background("#20242b", top="#3a4150")
            self.plotter.add_axes()
            layout.addWidget(self.plotter.interactor)
        except Exception as exc:  # OpenGL yoksa uygulama yine açılsın
            log.exception("3D görünüm başlatılamadı")
            label = QLabel(f"3D görünüm başlatılamadı:\n{exc}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)

    @property
    def available(self) -> bool:
        return self.plotter is not None

    def show_parts(self, parts: list[Part]) -> None:
        self.clear()
        self._parts = list(parts)
        if not self.plotter:
            return
        import pyvista as pv

        for part in parts:
            actor = self.plotter.add_mesh(
                pv.wrap(part.mesh),
                color=part_color(part.index),
                smooth_shading=False,
                show_edges=False,
                name=f"part_{part.index}",
                reset_camera=False,
            )
            self._actors[part.index] = actor
        self.plotter.reset_camera()
        self.plotter.render()

    def clear(self) -> None:
        self._actors.clear()
        self._parts = []
        self._selected = None
        if self.plotter:
            self.plotter.clear_actors()
            self.plotter.render()

    def set_part_visible(self, index: int, visible: bool) -> None:
        actor = self._actors.get(index)
        if actor is not None:
            actor.SetVisibility(bool(visible))
            self.plotter.render()

    def is_part_visible(self, index: int) -> bool:
        actor = self._actors.get(index)
        return bool(actor.GetVisibility()) if actor is not None else False

    def highlight_part(self, index: int | None) -> None:
        """Seçili parçayı sarıya boyar, diğerlerini yarı saydam yapar. None: vurguyu kaldır."""
        self._selected = index
        for i, actor in self._actors.items():
            prop = actor.GetProperty()
            if index is None:
                prop.SetColor(_rgb(part_color(i)))
                prop.SetOpacity(1.0)
            elif i == index:
                prop.SetColor(_rgb(HIGHLIGHT_COLOR))
                prop.SetOpacity(1.0)
            else:
                prop.SetColor(_rgb(part_color(i)))
                prop.SetOpacity(0.25)
        if self.plotter:
            self.plotter.render()

    def close_viewer(self) -> None:
        if self.plotter:
            self.plotter.close()
            self.plotter = None


def _rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]
