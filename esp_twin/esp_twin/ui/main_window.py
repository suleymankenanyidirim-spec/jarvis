"""Ana pencere: 3D görünüm + parça listesi + menüler."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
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
from esp_twin.core.model_loader.splitter import SplitCancelled
from esp_twin.core.secrets import KeyStore
from esp_twin.core.settings import AppSettings, SettingsStore

from .parts_panel import PartsPanel
from .settings_dialog import SettingsDialog
from .viewer import ModelViewer

OPEN_FILTER = "3D modeller (*.stl *.obj);;STL (*.stl);;OBJ (*.obj);;Tüm dosyalar (*)"
METER_THRESHOLD_MM = 1.0  # en büyük boyut bundan küçükse model metre cinsinden olabilir


class _LoadSignals(QObject):
    # nesil, (ağ, parçalar) ya da None, hata mesajı ya da ""
    done = Signal(int, object, str)


class MainWindow(QMainWindow):
    load_finished = Signal(bool)  # yükleme bitti (başarılı mı); iptalde False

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
        self.progress: QProgressDialog | None = None
        self._generation = 0
        self._loading_path: Path | None = None
        self._cancel_event: threading.Event | None = None
        self._load_signals = _LoadSignals(self)
        self._load_signals.done.connect(self._on_load_done)

        self.viewer = ModelViewer()
        self.parts_panel = PartsPanel(small_part_ratio_pct=self.settings.small_part_ratio_pct)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.viewer)
        self.splitter.addWidget(self.parts_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.setCentralWidget(self.splitter)
        self._fit_panel()

        self.parts_panel.part_selected.connect(self.viewer.highlight_parts)
        self.parts_panel.visibility_changed.connect(self.viewer.set_parts_visible)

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

    def _fit_panel(self) -> None:
        """Parça panelini tüm sütunlar sığacak genişliğe getirir."""
        want = self.parts_panel.preferred_width()
        sizes = self.splitter.sizes()
        total = sum(sizes) or self.width()
        if len(sizes) < 2 or sizes[1] < want:
            self.splitter.setSizes([max(total - want, 200), want])

    @staticmethod
    def _format_count(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    # ------------------------------------------------------------ model yükleme
    @property
    def is_loading(self) -> bool:
        return self._cancel_event is not None

    def open_dialog(self) -> None:
        if self.is_loading:
            return
        start = str(self.model_path.parent) if self.model_path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Model aç", start, OPEN_FILTER)
        if path:
            self.load_model(path)

    def load_model(self, path: str | Path) -> bool:
        """Modeli arka planda yükleyip parçalara ayırır.

        Hemen döner (yükleme başladıysa True). Bitince `load_finished` sinyali gelir.
        """
        if self.is_loading:
            return False
        path = Path(path)
        self._generation += 1
        gen = self._generation
        cancel = threading.Event()
        self._cancel_event = cancel
        self._loading_path = path
        self.open_action.setEnabled(False)

        self.progress = QProgressDialog(f"{path.name} yükleniyor…", "İptal", 0, 0, self)
        self.progress.setWindowTitle("Model yükleniyor")
        self.progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.progress.setMinimumDuration(0)
        self.progress.setAutoClose(False)
        self.progress.setAutoReset(False)
        self.progress.canceled.connect(self.cancel_loading)
        self.progress.show()
        self.statusBar().showMessage(f"{path.name} yükleniyor…")

        signals = self._load_signals

        def work() -> None:
            result, error = None, ""
            try:
                mesh = load_mesh(path)
                if cancel.is_set():
                    raise SplitCancelled()
                parts = split_parts(mesh, cancelled=cancel.is_set)
                result = (mesh, parts)
            except SplitCancelled:
                pass
            except ModelLoadError as exc:
                error = str(exc)
            except Exception as exc:  # beklenmeyen hata: kullanıcıya göster
                error = f"Beklenmeyen hata: {exc}"
            try:
                signals.done.emit(gen, result, error)
            except RuntimeError:
                pass  # pencere kapanmış

        threading.Thread(target=work, name="esp-twin-load", daemon=True).start()
        return True

    def cancel_loading(self) -> None:
        if not self.is_loading:
            return
        self._cancel_event.set()
        self._generation += 1  # gelecek sonuç yok sayılır
        self._end_loading()
        self.statusBar().showMessage("Yükleme iptal edildi.")
        self.load_finished.emit(False)

    def _end_loading(self) -> None:
        self._cancel_event = None
        self.open_action.setEnabled(True)
        if self.progress is not None:
            self.progress.canceled.disconnect(self.cancel_loading)
            self.progress.close()
            self.progress.deleteLater()
            self.progress = None

    def _on_load_done(self, gen: int, result, error: str) -> None:
        if gen != self._generation or not self.is_loading:
            return  # iptal edilmiş eski yükleme
        path = self._loading_path
        self._end_loading()
        if result is None:
            if error:
                QMessageBox.warning(self, "Model açılamadı", error)
            self.statusBar().showMessage("Model açılamadı." if error else "Yükleme iptal edildi.")
            self.load_finished.emit(False)
            return

        mesh, parts = result
        size = float(max(mesh.extents)) if len(mesh.faces) else 0.0
        if 0 < size < METER_THRESHOLD_MM:
            answer = QMessageBox.question(
                self,
                "Birim",
                f"Modelin en büyük boyutu {size:g} mm. Model metre cinsinden olabilir. "
                "1000 ile ölçeklensin mi?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                for part in parts:
                    part.mesh.apply_scale(1000.0)

        self.model_path = path
        self.parts = parts
        self.viewer.show_parts(parts)
        self.parts_panel.set_parts(parts, path.name)
        self._fit_panel()
        self.export_action.setEnabled(bool(parts))
        self.setWindowTitle(f"{path.name} — {APP_NAME} {__version__}")
        faces = sum(p.face_count for p in parts)
        self.statusBar().showMessage(
            f"{path.name}: {self._format_count(faces)} üçgen, {self._format_count(len(parts))} parça"
        )
        self.load_finished.emit(True)

    # ------------------------------------------------------------- dışa aktarma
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
        try:
            accepted = dialog.exec()
            if accepted:
                self.settings = dialog.settings
                self.statusBar().showMessage("Ayarlar kaydedildi.")
        finally:
            dialog.deleteLater()  # her açılışta yeni dialog birikmesin
        if accepted and self.parts_panel.small_part_ratio_pct != self.settings.small_part_ratio_pct:
            self.parts_panel.small_part_ratio_pct = self.settings.small_part_ratio_pct
            if self.parts and self.model_path:
                self.parts_panel.set_parts(self.parts, self.model_path.name)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        if self.is_loading:
            self.cancel_loading()
        self.viewer.close_viewer()
        super().closeEvent(event)
