"""Parça listesi paneli.

Sınır kutusu köşegeni modelin köşegeninin `small_part_ratio_pct` yüzdesinden küçük
parçalar tek bir "Küçük parçalar (N)" satırında gruplanır. Ölçüt üçgen sayısı değil
boyuttur: 12 üçgenlik büyük bir plaka küçük sayılmaz; binlerce kırıntılı modellerde tablo böylece hızlı kalır.
"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from esp_twin.core.model_loader import Part
from esp_twin.core.settings import DEFAULT_SMALL_PART_RATIO_PCT

from .viewer import part_color

COLUMNS = ("Ad", "Üçgen", "Hacim (cm³)", "Boyut (mm)", "Kapalı")
GROUP_COLOR = "#808080"
# Tek bir küçük parça için grup satırı açılmaz
GROUP_MIN_COUNT = 2


class PartsPanel(QWidget):
    part_selected = Signal(object)  # list[int] ya da None
    visibility_changed = Signal(object, bool)  # list[int], görünür mü

    def __init__(self, parent: QWidget | None = None, small_part_ratio_pct: float = DEFAULT_SMALL_PART_RATIO_PCT):
        super().__init__(parent)
        self.small_part_ratio_pct = small_part_ratio_pct
        self._parts: list[Part] = []
        self._rows: list[list[int]] = []  # satır → parça numaraları
        self._row_of_part: dict[int, int] = {}
        self._updating = False

        self.summary = QLabel("Model yüklenmedi. Dosya → Aç (Ctrl+O)")
        self.summary.setWordWrap(True)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.itemChanged.connect(self._on_item_changed)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.table)

    @property
    def parts(self) -> list[Part]:
        return list(self._parts)

    def preferred_width(self) -> int:
        """Tüm sütunların (Kapalı dahil) sığacağı genişlik."""
        cols = sum(
            max(self.table.columnWidth(c), self.table.horizontalHeader().sectionSizeHint(c))
            for c in range(self.table.columnCount())
        )
        frame = 2 * self.table.frameWidth() + self.table.verticalScrollBar().sizeHint().width()
        margins = self.layout().contentsMargins()
        return cols + frame + margins.left() + margins.right() + 4

    def set_parts(self, parts: list[Part], source_name: str = "") -> None:
        self._updating = True
        self._parts = list(parts)
        is_small = self._small_mask(parts)
        big = [p for p, s in zip(parts, is_small) if not s]
        small = [p for p, s in zip(parts, is_small) if s]
        if len(small) < GROUP_MIN_COUNT:
            big, small = list(parts), []
        self._rows = [[p.index] for p in big] + ([[p.index for p in small]] if small else [])
        self._row_of_part = {i: r for r, idx in enumerate(self._rows) for i in idx}

        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self._rows))
        for row, part in enumerate(big):
            vol = part.volume_cm3
            x, y, z = part.extents_mm
            self._set_row(row, part.name, part_color(part.index), str(part.face_count),
                          f"{vol:.2f}" if vol is not None else "—",
                          f"{x:.1f} × {y:.1f} × {z:.1f}",
                          "evet" if part.is_watertight else "hayır")
        if small:
            faces = sum(p.face_count for p in small)
            self._set_row(len(big), f"Küçük parçalar ({len(small)})", GROUP_COLOR, str(faces),
                          "—", "—", "—")
            self.table.item(len(big), 0).setToolTip(
                f"Boyutu modelin %{self.small_part_ratio_pct:g}'inden küçük parçalar. "
                "Onay kutusu hepsini gizler/gösterir."
            )
        self.table.setUpdatesEnabled(True)
        self._updating = False

        prefix = f"{source_name}: " if source_name else ""
        self.summary.setText(f"{prefix}{len(parts)} parça bulundu.")

    def _small_mask(self, parts: list[Part]) -> np.ndarray:
        """Parça köşegeni < modelin köşegeni × yüzde ise küçük."""
        if not parts or self.small_part_ratio_pct <= 0:
            return np.zeros(len(parts), dtype=bool)
        bounds = np.array([p.mesh.bounds for p in parts])  # (n, 2, 3)
        diag = np.linalg.norm(bounds[:, 1] - bounds[:, 0], axis=1)
        model_diag = np.linalg.norm(bounds[:, 1].max(axis=0) - bounds[:, 0].min(axis=0))
        return diag < model_diag * self.small_part_ratio_pct / 100.0

    def _set_row(self, row: int, name: str, color: str, *cells: str) -> None:
        item = QTableWidgetItem(name)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked)
        item.setData(Qt.ItemDataRole.DecorationRole, QColor(color))
        item.setToolTip("Onay kutusu: görünür / gizli")
        self.table.setItem(row, 0, item)
        for col, text in enumerate(cells, start=1):
            cell = QTableWidgetItem(text)
            if col in (1, 2):
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, col, cell)

    def clear(self) -> None:
        self.set_parts([])
        self.summary.setText("Model yüklenmedi. Dosya → Aç (Ctrl+O)")

    def select_part(self, index: int | None) -> None:
        if index is None:
            self.table.clearSelection()
        else:
            self.table.selectRow(self._row_of_part[index])

    def _on_selection(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            self.part_selected.emit(None)
            return
        item = self.table.item(rows[0], 0)
        if item.checkState() != Qt.CheckState.Checked:
            item.setCheckState(Qt.CheckState.Checked)  # gizli parça seçilince görünür olsun
        self.part_selected.emit(list(self._rows[rows[0]]))

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating or item.column() != 0:
            return
        self.visibility_changed.emit(
            list(self._rows[item.row()]), item.checkState() == Qt.CheckState.Checked
        )
