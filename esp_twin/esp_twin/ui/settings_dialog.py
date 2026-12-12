"""Ayarlar ekranı: ajan başına model seçimi ve API anahtarları."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from esp_twin.core.agents import PROVIDERS, AgentRole, get_provider
from esp_twin.core.agents import llm
from esp_twin.core.secrets import KeyStore, KeyStoreError
from esp_twin.core.settings import AgentConfig, AppSettings, SettingsStore


class _TestSignals(QObject):
    finished = Signal(str, bool, str)  # rol, başarılı mı, mesaj


class _ConnectionTest(QRunnable):
    """Bağlantı testini arka planda yapar (litellm içe aktarma + ağ isteği yavaş)."""

    def __init__(self, role: AgentRole, cfg: AgentConfig, settings: AppSettings,
                 keystore: KeyStore, api_key: str | None):
        super().__init__()
        self.signals = _TestSignals()
        self._args = (role, cfg, settings, keystore, api_key)

    def run(self) -> None:
        role, cfg, settings, keystore, api_key = self._args
        ok, msg = llm.test_connection(cfg, settings, keystore, api_key=api_key)
        self.signals.finished.emit(role.value, ok, msg)


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, store: SettingsStore, keystore: KeyStore,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Ayarlar")
        self.setMinimumWidth(720)
        self._settings = settings
        self._store = store
        self._keystore = keystore
        self._ollama_models: list[str] = []
        self._running_tests: list[_ConnectionTest] = []

        self.provider_boxes: dict[AgentRole, QComboBox] = {}
        self.model_boxes: dict[AgentRole, QComboBox] = {}
        self.test_buttons: dict[AgentRole, QPushButton] = {}
        self.test_labels: dict[AgentRole, QLabel] = {}
        self.key_edits: dict[str, QLineEdit] = {}
        self.key_status: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_agents_group())
        layout.addWidget(self._build_keys_group())

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Kaydet")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        self.buttons.accepted.connect(self.save_and_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    # ----------------------------------------------------------- arayüz kurulumu
    def _build_agents_group(self) -> QGroupBox:
        box = QGroupBox("Ajanlar: her ajan için sağlayıcı ve model (LiteLLM)")
        grid = QGridLayout(box)
        for col, title in enumerate(("Ajan", "Sağlayıcı", "Model", "")):
            grid.addWidget(QLabel(f"<b>{title}</b>"), 0, col)

        for r, role in enumerate(AgentRole, start=1):
            cfg = self._settings.agents[role]
            name = QLabel(role.label)
            name.setToolTip(role.description)

            provider = QComboBox()
            for p in PROVIDERS.values():
                provider.addItem(p.label, p.id)
            provider.setCurrentIndex(provider.findData(cfg.provider))

            model = QComboBox()
            model.setEditable(True)
            model.setMinimumWidth(240)
            model.setToolTip("Listeden seçin ya da LiteLLM model adını elle yazın")
            self._fill_models(model, cfg.provider)
            model.setCurrentText(cfg.model)

            test = QPushButton("Bağlantıyı test et")
            status = QLabel("")
            status.setWordWrap(True)
            status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

            provider.currentIndexChanged.connect(lambda _i, role=role: self._on_provider_changed(role))
            test.clicked.connect(lambda _c=False, role=role: self.start_connection_test(role))

            grid.addWidget(name, 2 * r - 1, 0)
            grid.addWidget(provider, 2 * r - 1, 1)
            grid.addWidget(model, 2 * r - 1, 2)
            grid.addWidget(test, 2 * r - 1, 3)
            hint = QLabel(f"<small>{role.description}</small>")
            grid.addWidget(hint, 2 * r, 0, 1, 2)
            grid.addWidget(status, 2 * r, 2, 1, 2)

            self.provider_boxes[role] = provider
            self.model_boxes[role] = model
            self.test_buttons[role] = test
            self.test_labels[role] = status
        return box

    def _build_keys_group(self) -> QGroupBox:
        box = QGroupBox("API anahtarları (işletim sisteminin anahtar zincirinde saklanır)")
        grid = QGridLayout(box)
        row = 0
        if not self._keystore.is_available():
            warn = QLabel(
                "⚠ Kullanılabilir bir anahtar zinciri bulunamadı "
                f"({self._keystore.backend_name()}). Anahtarlar kaydedilemeyebilir."
            )
            warn.setWordWrap(True)
            grid.addWidget(warn, row, 0, 1, 4)
            row += 1

        for p in PROVIDERS.values():
            if not p.needs_key:
                continue
            edit = QLineEdit()
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            status = QLabel()
            delete = QPushButton("Sil")
            delete.clicked.connect(lambda _c=False, pid=p.id: self._delete_key(pid))
            grid.addWidget(QLabel(p.label), row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(status, row, 2)
            grid.addWidget(delete, row, 3)
            self.key_edits[p.id] = edit
            self.key_status[p.id] = status
            self._refresh_key_status(p.id)
            row += 1

        self.ollama_url = QLineEdit(self._settings.ollama_base_url)
        fetch = QPushButton("Modelleri getir")
        fetch.setToolTip("Yerel Ollama sunucusundaki modelleri öneri listesine ekler")
        fetch.clicked.connect(self.fetch_ollama_models)
        self.ollama_status = QLabel("")
        url_row = QHBoxLayout()
        url_row.addWidget(self.ollama_url)
        url_row.addWidget(fetch)
        grid.addWidget(QLabel("Ollama adresi"), row, 0)
        grid.addLayout(url_row, row, 1)
        grid.addWidget(self.ollama_status, row, 2, 1, 2)
        return box

    # ------------------------------------------------------------- yardımcılar
    def _fill_models(self, combo: QComboBox, provider_id: str) -> None:
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        names = list(get_provider(provider_id).suggested_models)
        if provider_id == "ollama":
            names = self._ollama_models + [n for n in names if n not in self._ollama_models]
        combo.addItems(names)
        combo.setCurrentText(current)
        combo.blockSignals(False)

    def _on_provider_changed(self, role: AgentRole) -> None:
        provider_id = self.provider_boxes[role].currentData()
        combo = self.model_boxes[role]
        self._fill_models(combo, provider_id)
        combo.setCurrentIndex(0 if combo.count() else -1)
        self.test_labels[role].setText("")

    def _refresh_key_status(self, provider_id: str) -> None:
        saved = self._keystore.has_key(provider_id)
        self.key_status[provider_id].setText("✓ kayıtlı" if saved else "kayıtlı değil")
        self.key_edits[provider_id].setPlaceholderText(
            "Değiştirmek için yeni anahtarı yazın" if saved else "Anahtarı yapıştırın"
        )

    def _delete_key(self, provider_id: str) -> None:
        try:
            self._keystore.delete_key(provider_id)
        except KeyStoreError as exc:
            QMessageBox.warning(self, "Anahtar silinemedi", str(exc))
        self.key_edits[provider_id].clear()
        self._refresh_key_status(provider_id)

    def collect_settings(self) -> AppSettings:
        """Formdaki değerlerden yeni bir AppSettings üretir (kaydetmez)."""
        agents = {
            role: AgentConfig(self.provider_boxes[role].currentData(),
                              self.model_boxes[role].currentText().strip())
            for role in AgentRole
        }
        url = self.ollama_url.text().strip() or self._settings.ollama_base_url
        return AppSettings(agents=agents, ollama_base_url=url)

    def fetch_ollama_models(self) -> None:
        models = llm.list_ollama_models(self.ollama_url.text().strip())
        self._ollama_models = models
        self.ollama_status.setText(
            f"{len(models)} model bulundu" if models else "Ollama'ya ulaşılamadı"
        )
        for role in AgentRole:
            if self.provider_boxes[role].currentData() == "ollama":
                self._fill_models(self.model_boxes[role], "ollama")

    # ----------------------------------------------------------- bağlantı testi
    def start_connection_test(self, role: AgentRole) -> None:
        settings = self.collect_settings()
        cfg = settings.agents[role]
        if not cfg.model:
            self.test_labels[role].setText("Model adı boş.")
            return
        typed = self.key_edits.get(cfg.provider)
        api_key = typed.text().strip() if typed is not None and typed.text().strip() else None
        task = _ConnectionTest(role, cfg, settings, self._keystore, api_key)
        task.signals.finished.connect(self._on_test_finished)
        self._running_tests.append(task)
        self.test_buttons[role].setEnabled(False)
        self.test_labels[role].setText("Deneniyor…")
        QThreadPool.globalInstance().start(task)

    def _on_test_finished(self, role_value: str, ok: bool, msg: str) -> None:
        role = AgentRole(role_value)
        self.test_buttons[role].setEnabled(True)
        color = "#2e7d32" if ok else "#c62828"
        label = self.test_labels[role]
        label.setText(f'<span style="color:{color}">{"✓" if ok else "✗"}</span> {_escape(msg)}')
        self._running_tests = [t for t in self._running_tests if t.signals is not self.sender()]

    # ------------------------------------------------------------------ kaydet
    def save_and_accept(self) -> None:
        settings = self.collect_settings()
        empty = [r.label for r, c in settings.agents.items() if not c.model]
        if empty:
            QMessageBox.warning(self, "Eksik model", "Model adı boş: " + ", ".join(empty))
            return
        try:
            for pid, edit in self.key_edits.items():
                if edit.text().strip():
                    self._keystore.set_key(pid, edit.text())
                    edit.clear()
                    self._refresh_key_status(pid)
        except KeyStoreError as exc:
            QMessageBox.critical(self, "Anahtar kaydedilemedi", str(exc))
            return
        try:
            self._store.save(settings)
        except OSError as exc:
            QMessageBox.critical(self, "Ayarlar kaydedilemedi", str(exc))
            return
        self._settings = settings
        self.accept()

    @property
    def settings(self) -> AppSettings:
        return self._settings


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
