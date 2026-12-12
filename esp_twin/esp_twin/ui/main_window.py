"""Ana pencere: 3D görünüm + parça listesi + menüler."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QWidget,
)

from esp_twin import APP_NAME, __version__
from esp_twin.core.model_loader import (
    ModelLoadError,
    Part,
    export_obj,
    load_mesh,
    split_parts,
)
from esp_twin.core.secrets import KeyStore
from esp_twin.core.settings import AppSettings, SettingsStore

from .parts_panel import PartsPanel
from .settings_dialog import SettingsDialog
from .viewer import ModelViewer

OPEN_FILTER = "3D modeller (*.stl *.obj);;STL (*.stl);;OBJ (*.obj);;Tüm dosyalar (*)"


class MainWindow(QMainWindow):
    def __init__(self, store: SettingsStore | None = None, keystore: KeyStore | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1280, 800)
        self.store = store or SettingsStore()
        self.keystore = keystore or KeyStore()
        self.settings: AppSettings = self.store.load()
        self.model_path: Path | None = None
        self.parts: list[Part] = []

        self.viewer = ModelViewer()
        self.parts_panel = PartsPanel()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.viewer)
        splitter.addWidget(self.parts_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([900, 380])
        self.setCentralWidget(splitter)

        self.parts_panel.part_selected.connect(self.viewer.highlight_part)
        self.parts_panel.visibility_changed.connect(self.viewer.set_part_visible)

        self._build_menus()
        self.statusBar().showMessage("Hazır. Bir STL/OBJ dosyası açın.")

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&Dosya")
        self.open_action = QAction("&Aç…", self, shortcut=QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self.open_dialog)
        self.export_action = QAction("OBJ olarak &dışa aktar…", self, shortcut="Ctrl+E")
        self.export_action.setEnabled(False)
        self.export_action.triggered.connect(self.export_dialog)
        quit_action = QAction("Çı&kış", self, shortcut=QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addActions([self.open_action, self.export_action])
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        settings_menu = self.menuBar().addMenu("&Ayarlar")
        self.settings_action = QAction("&Ayarlar…", self, shortcut="Ctrl+,")
        self.settings_action.triggered.connect(self.open_settings)
        settings_menu.addAction(self.settings_action)

    # -------------------------------------------------------------- model işleri
    def open_dialog(self) -> None:
        start = str(self.model_path.parent) if self.model_path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Model aç", start, OPEN_FILTER)
        if path:
            self.load_model(path)

    def load_model(self, path: str | Path) -> bool:
        """Modeli yükler, parçalara ayırır, gösterir. Başarılıysa True."""
        path = Path(path)
        error: str | None = None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            mesh = load_mesh(path)
            parts = split_parts(mesh)
        except ModelLoadError as exc:
            error = str(exc)
        finally:
            QApplication.restoreOverrideCursor()
        if error is not None:
            QMessageBox.warning(self, "Model açılamadı", error)
            return False

        self.model_path = path
        self.parts = parts
        self.viewer.show_parts(parts)
        self.parts_panel.set_parts(parts, path.name)
        self.export_action.setEnabled(bool(parts))
        self.setWindowTitle(f"{path.name} — {APP_NAME} {__version__}")
        self.statusBar().showMessage(
            f"{path.name}: {len(mesh.faces):,} üçgen, {len(parts)} parça".replace(",", ".")
        )
        return True

    def export_dialog(self) -> None:
        if not self.parts or not self.model_path:
            return
        default = str(self.model_path.with_suffix(".obj"))
        path, _ = QFileDialog.getSaveFileName(self, "OBJ olarak kaydet", default, "OBJ (*.obj)")
        if path:
            self.export_model(path)

    def export_model(self, path: str | Path) -> Path | None:
        try:
            out = export_obj([(p.name.replace(" ", "_"), p.mesh) for p in self.parts], path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Dışa aktarılamadı", str(exc))
            return None
        self.statusBar().showMessage(f"Kaydedildi: {out}")
        return out

    # ------------------------------------------------------------------ ayarlar
    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self.store, self.keystore, self)
        if dialog.exec():
            self.settings = dialog.settings
            self.statusBar().showMessage("Ayarlar kaydedildi.")

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.viewer.close_viewer()
        super().closeEvent(event)
