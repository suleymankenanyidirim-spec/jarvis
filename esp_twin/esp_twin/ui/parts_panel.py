"""Parça listesi paneli."""

from __future__ import annotations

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

from .viewer import part_color

COLUMNS = ("Ad", "Üçgen", "Hacim (cm³)", "Boyut (mm)", "Kapalı")


class PartsPanel(QWidget):
    part_selected = Signal(object)  # int ya da None
    visibility_changed = Signal(int, bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._parts: list[Part] = []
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
        header.setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.itemChanged.connect(self._on_item_changed)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.table)

    @property
    def parts(self) -> list[Part]:
        return list(self._parts)

    def set_parts(self, parts: list[Part], source_name: str = "") -> None:
        self._updating = True
        self._parts = list(parts)
        self.table.setRowCount(len(parts))
        for row, part in enumerate(parts):
            name = QTableWidgetItem(part.name)
            name.setFlags(name.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            name.setCheckState(Qt.CheckState.Checked)
            name.setData(Qt.ItemDataRole.DecorationRole, QColor(part_color(part.index)))
            name.setToolTip("Onay kutusu: görünür / gizli")
            vol = part.volume_cm3
            x, y, z = part.extents_mm
            cells = (
                name,
                _num_item(str(part.face_count)),
                _num_item(f"{vol:.2f}" if vol is not None else "—"),
                QTableWidgetItem(f"{x:.1f} × {y:.1f} × {z:.1f}"),
                QTableWidgetItem("evet" if part.is_watertight else "hayır"),
            )
            for col, item in enumerate(cells):
                self.table.setItem(row, col, item)
        self._updating = False

        prefix = f"{source_name}: " if source_name else ""
        self.summary.setText(f"{prefix}{len(parts)} parça bulundu.")

    def clear(self) -> None:
        self.set_parts([])
        self.summary.setText("Model yüklenmedi. Dosya → Aç (Ctrl+O)")

    def select_part(self, index: int | None) -> None:
        if index is None:
            self.table.clearSelection()
        else:
            self.table.selectRow(index)

    def _on_selection(self) -> None:
        rows = {i.row() for i in self.table.selectedIndexes()}
        self.part_selected.emit(self._parts[min(rows)].index if rows else None)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating or item.column() != 0:
            return
        part = self._parts[item.row()]
        self.visibility_changed.emit(part.index, item.checkState() == Qt.CheckState.Checked)


def _num_item(text: str) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item
