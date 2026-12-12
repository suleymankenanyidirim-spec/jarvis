from PySide6.QtCore import Qt

from esp_twin.core.agents import AgentRole
from esp_twin.core.secrets import KeyStore
from esp_twin.core.settings import SettingsStore
from esp_twin.ui.main_window import MainWindow
from esp_twin.ui.settings_dialog import SettingsDialog


def _window(qtbot, tmp_path):
    win = MainWindow(store=SettingsStore(tmp_path / "settings.json"), keystore=KeyStore())
    qtbot.addWidget(win)
    win.show()
    return win


def _load(qtbot, win, path):
    # Yükleme artık arka planda: bitiş sinyalini bekle
    with qtbot.waitSignal(win.load_finished, timeout=20000) as blocker:
        assert win.load_model(path)
    return blocker.args[0]


def test_load_model_lists_parts_and_shows_them(qtbot, tmp_path, two_box_stl, memory_keyring):
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, two_box_stl)
    table = win.parts_panel.table
    assert table.rowCount() == 2
    assert table.item(0, 0).text() == "Parça 1"
    assert table.item(0, 2).text() == "8.00"
    assert win.export_action.isEnabled()
    assert "2 parça" in win.parts_panel.summary.text()

    if win.viewer.available:
        assert win.viewer.is_part_visible(1)
        table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        assert not win.viewer.is_part_visible(1)
        win.parts_panel.select_part(0)
        assert win.viewer._selected == [0]

    out = win.export_model(tmp_path / "cikti.obj")
    assert out is not None and out.exists()


def test_load_failure_shows_warning(qtbot, tmp_path, monkeypatch, memory_keyring):
    win = _window(qtbot, tmp_path)
    shown = []
    monkeypatch.setattr("esp_twin.ui.main_window.QMessageBox.warning",
                        lambda *a, **k: shown.append(a[2]))
    assert not _load(qtbot, win, tmp_path / "yok.stl")
    assert shown and "bulunamadı" in shown[0]
    assert win.parts_panel.table.rowCount() == 0


def test_settings_dialog_saves_models_and_keys(qtbot, tmp_path, memory_keyring):
    store = SettingsStore(tmp_path / "settings.json")
    ks = KeyStore()
    dlg = SettingsDialog(store.load(), store, ks)
    qtbot.addWidget(dlg)

    prov = dlg.provider_boxes[AgentRole.ELECTRONICS]
    prov.setCurrentIndex(prov.findData("ollama"))
    assert dlg.model_boxes[AgentRole.ELECTRONICS].currentText() == "llama3.2"
    dlg.model_boxes[AgentRole.AUDITOR].setCurrentText("claude-opus-5-5")
    dlg.key_edits["gemini"].setText("gm-anahtar")
    dlg.save_and_accept()

    assert dlg.result() == SettingsDialog.DialogCode.Accepted
    loaded = store.load()
    assert loaded.agents[AgentRole.ELECTRONICS].provider == "ollama"
    assert loaded.agents[AgentRole.AUDITOR].model == "claude-opus-5-5"
    assert ks.get_key("gemini") == "gm-anahtar"
    assert "gm-anahtar" not in store.path.read_text()
    assert dlg.key_status["gemini"].text() == "✓ kayıtlı"

    dlg2 = SettingsDialog(store.load(), store, ks)
    qtbot.addWidget(dlg2)
    dlg2._delete_key("gemini")
    assert not ks.has_key("gemini")


def test_connection_test_runs_in_background(qtbot, tmp_path, memory_keyring, monkeypatch):
    from esp_twin.core.agents import llm

    monkeypatch.setattr(llm, "complete", lambda messages, **kw: "OK")
    store = SettingsStore(tmp_path / "settings.json")
    dlg = SettingsDialog(store.load(), store, KeyStore())
    qtbot.addWidget(dlg)
    dlg.key_edits["anthropic"].setText("sk-test")
    dlg.start_connection_test(AgentRole.MODEL)
    qtbot.waitUntil(lambda: dlg.test_buttons[AgentRole.MODEL].isEnabled(), timeout=5000)
    assert "Bağlantı başarılı" in dlg.test_labels[AgentRole.MODEL].text()
