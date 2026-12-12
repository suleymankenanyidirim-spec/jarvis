"""Hatalar 2–6: arayüz düzeltmeleri."""

import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QGroupBox, QMessageBox

from esp_twin.core.agents import AgentRole
from esp_twin.core.secrets import KeyStore
from esp_twin.core.settings import AppSettings, SettingsStore
from esp_twin.ui.main_window import MainWindow
from esp_twin.ui.settings_dialog import SettingsDialog

ROOT = Path(__file__).resolve().parents[1]


def _window(qtbot, tmp_path):
    win = MainWindow(store=SettingsStore(tmp_path / "settings.json"), keystore=KeyStore())
    qtbot.addWidget(win)
    win.show()
    return win


def _load(qtbot, win, path, timeout=20000):
    with qtbot.waitSignal(win.load_finished, timeout=timeout) as blocker:
        assert win.load_model(path)
    return blocker.args[0]


# ------------------------------------------------------------------ 2) çok parça
def test_many_parts_open_fast_with_single_actor(qtbot, tmp_path, kirintili_stl, memory_keyring):
    win = _window(qtbot, tmp_path)
    t0 = time.perf_counter()
    assert _load(qtbot, win, kirintili_stl)
    elapsed = time.perf_counter() - t0
    assert len(win.parts) == 3001
    assert elapsed < 3.0, f"{elapsed:.1f} sn"

    table = win.parts_panel.table
    assert table.rowCount() == 3  # 2 büyük parça + "Küçük parçalar (2999)"
    assert table.item(2, 0).text() == "Küçük parçalar (2999)"

    if win.viewer.available:
        assert win.viewer.actor_count() == 1
        assert "part_id" in win.viewer.polydata.cell_data
        # Grup satırı gizlenince tüm küçük parçalar gizlenir
        table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
        assert not win.viewer.is_part_visible(2) and not win.viewer.is_part_visible(3000)
        assert win.viewer.is_part_visible(0)
        assert win.viewer.polydata.n_cells == 320 + 320
        win.parts_panel.select_part(0)
        assert win.viewer._selected == [0]


def test_small_part_threshold_is_configurable(qtbot, tmp_path, kirintili_stl, memory_keyring):
    store = SettingsStore(tmp_path / "settings.json")
    s = AppSettings()
    s.small_part_ratio_pct = 0.0  # gruplama kapalı
    store.save(s)
    assert store.load().small_part_ratio_pct == 0.0
    win = MainWindow(store=store, keystore=KeyStore())
    qtbot.addWidget(win)
    assert _load(qtbot, win, kirintili_stl)
    assert win.parts_panel.table.rowCount() == 3001


# ------------------------------------------------------- 3) arka planda yükleme
def test_loading_runs_in_background_and_can_be_cancelled(qtbot, tmp_path, robot_kol_stl,
                                                         monkeypatch, memory_keyring):
    import esp_twin.ui.main_window as mw

    gate = threading.Event()
    real_load = mw.load_mesh
    main_thread = threading.get_ident()
    seen = {}

    def slow_load(path):
        seen["thread"] = threading.get_ident()
        gate.wait(5)
        return real_load(path)

    monkeypatch.setattr(mw, "load_mesh", slow_load)
    win = _window(qtbot, tmp_path)
    assert win.load_model(robot_kol_stl)
    # load_model hemen döner; yükleme sürerken Aç menüsü kapalı, ilerleme görünür
    assert win.is_loading
    assert not win.open_action.isEnabled()
    assert win.progress is not None and win.progress.isVisible()
    with qtbot.waitSignal(win.load_finished, timeout=5000) as blocker:
        win.cancel_loading()
        gate.set()
    assert blocker.args == [False]
    assert seen["thread"] != main_thread
    assert win.open_action.isEnabled() and not win.is_loading
    assert win.parts == []  # iptal edilen sonuç uygulanmaz

    # Sonraki yükleme normal çalışır
    assert _load(qtbot, win, robot_kol_stl)
    assert len(win.parts) == 4


def test_background_load_error_message_kept(qtbot, tmp_path, monkeypatch, memory_keyring):
    win = _window(qtbot, tmp_path)
    shown = []
    monkeypatch.setattr("esp_twin.ui.main_window.QMessageBox.warning",
                        lambda *a, **k: shown.append((a[1], a[2])))
    assert not _load(qtbot, win, tmp_path / "yok.stl")
    assert shown[0][0] == "Model açılamadı" and "Dosya bulunamadı" in shown[0][1]


# ---------------------------------------------------------------- 4) sızıntı
def test_settings_dialog_is_deleted_after_close(qtbot, tmp_path, monkeypatch, memory_keyring):
    win = _window(qtbot, tmp_path)
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: 0)
    for _ in range(5):
        win.open_settings()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qtbot.wait(50)
    assert win.findChildren(SettingsDialog) == []


# ------------------------------------------- 5) bağlantı testi kapanışı bekletmez
def test_connection_test_ignored_after_dialog_deleted(qtbot, tmp_path, monkeypatch, memory_keyring):
    import shiboken6
    from esp_twin.core.agents import llm

    def slow(messages, **kw):
        time.sleep(0.3)
        return "OK"

    monkeypatch.setattr(llm, "complete", slow)
    store = SettingsStore(tmp_path / "settings.json")
    dlg = SettingsDialog(store.load(), store, KeyStore())
    dlg.key_edits["anthropic"].setText("sk-test")
    dlg.start_connection_test(AgentRole.MODEL)
    worker = dlg._threads[-1]
    assert isinstance(worker, threading.Thread) and worker.daemon
    shiboken6.delete(dlg)
    worker.join(2)
    qtbot.wait(100)  # sonuç sinyali silinmiş dialoga ulaşmamalı, çökme olmamalı


def test_app_quits_quickly_while_connection_test_running(tmp_path):
    script = textwrap.dedent(f"""
        import sys, time
        sys.path.insert(0, {str(ROOT)!r})
        import keyring
        sys.path.insert(0, {str(ROOT / 'tests')!r})
        from conftest import MemoryKeyring
        keyring.set_keyring(MemoryKeyring())
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from esp_twin.core.agents import llm, AgentRole
        from esp_twin.core.secrets import KeyStore
        from esp_twin.core.settings import SettingsStore
        from esp_twin.ui.settings_dialog import SettingsDialog
        llm.complete = lambda messages, **kw: time.sleep(30) or "OK"
        app = QApplication([])
        store = SettingsStore({str(tmp_path / 's.json')!r})
        dlg = SettingsDialog(store.load(), store, KeyStore())
        dlg.show()
        dlg.key_edits["anthropic"].setText("sk")
        dlg.start_connection_test(AgentRole.MODEL)
        def quit_():
            print("QUIT", time.time(), flush=True)
            dlg.close()
            app.quit()
        QTimer.singleShot(300, quit_)
        app.exec()
    """)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60)
    end = time.time()
    quit_lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("QUIT")]
    assert quit_lines, proc.stdout + proc.stderr
    assert end - float(quit_lines[0].split()[1]) < 1.0


# ----------------------------------------------------------- 6) küçük hatalar
def test_status_bar_number_format(qtbot, tmp_path, robot_kol_stl, memory_keyring):
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, robot_kol_stl)
    n = sum(p.face_count for p in win.parts)
    assert win.statusBar().currentMessage() == f"robot_kol.stl: {n} üçgen, 4 parça"
    assert win._format_count(1310720) == "1.310.720"


@pytest.mark.parametrize("answer, expected", [(QMessageBox.StandardButton.Yes, 50.0),
                                              (QMessageBox.StandardButton.No, 0.05)])
def test_meter_scaled_model_asks_to_scale(qtbot, tmp_path, metre_kutu_stl, monkeypatch,
                                          memory_keyring, answer, expected):
    asked = []
    monkeypatch.setattr("esp_twin.ui.main_window.QMessageBox.question",
                        lambda *a, **k: asked.append(a[2]) or answer)
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, metre_kutu_stl)
    assert asked and "metre" in asked[0] and "1000" in asked[0]
    assert max(win.parts[0].extents_mm) == pytest.approx(expected)


def test_mm_model_does_not_ask(qtbot, tmp_path, robot_kol_stl, monkeypatch, memory_keyring):
    asked = []
    monkeypatch.setattr("esp_twin.ui.main_window.QMessageBox.question",
                        lambda *a, **k: asked.append(1) or QMessageBox.StandardButton.Yes)
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, robot_kol_stl)
    assert asked == []


def test_ollama_fetch_runs_in_background(qtbot, tmp_path, monkeypatch, memory_keyring):
    from esp_twin.core.agents import llm

    main_thread = threading.get_ident()
    seen = {}

    def fake_list(url, timeout=2.0):
        seen["thread"] = threading.get_ident()
        return ["llama3.2:latest", "qwen2.5vl:7b"]

    monkeypatch.setattr(llm, "list_ollama_models", fake_list)
    store = SettingsStore(tmp_path / "settings.json")
    dlg = SettingsDialog(store.load(), store, KeyStore())
    qtbot.addWidget(dlg)
    dlg.fetch_ollama_models()
    qtbot.waitUntil(lambda: "2 model" in dlg.ollama_status.text(), timeout=3000)
    assert seen["thread"] != main_thread


def test_ollama_url_in_local_model_group(qtbot, tmp_path, memory_keyring):
    store = SettingsStore(tmp_path / "settings.json")
    dlg = SettingsDialog(store.load(), store, KeyStore())
    qtbot.addWidget(dlg)
    group = dlg.ollama_url.parent()
    while group is not None and not isinstance(group, QGroupBox):
        group = group.parent()
    assert group is not None and group.title() == "Yerel model"


def test_bat_files_and_gitattributes():
    attrs = (ROOT / ".gitattributes").read_text()
    assert "*.bat text eol=crlf" in attrs
    start = (ROOT / "BASLAT.bat").read_text()
    assert "if errorlevel 1 pause" in start
    for name in ("BASLAT.bat", "KUR.bat"):
        text = (ROOT / name).read_text()
        assert "py -3" in text
        # Mağaza'nın sahte python.exe'si "where" ile bulunur ama çalışmaz
        assert "python --version >nul 2>nul" in text and "where python" not in text


def test_parts_panel_fits_columns_and_shows_hidden_on_select(qtbot, tmp_path, robot_kol_stl,
                                                             memory_keyring):
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, robot_kol_stl)
    table = win.parts_panel.table
    qtbot.wait(50)
    needed = sum(table.columnWidth(c) for c in range(table.columnCount()))
    assert table.viewport().width() >= needed

    item = table.item(1, 0)
    item.setCheckState(Qt.CheckState.Unchecked)
    if win.viewer.available:
        assert not win.viewer.is_part_visible(1)
    win.parts_panel.select_part(1)
    assert item.checkState() == Qt.CheckState.Checked
    if win.viewer.available:
        assert win.viewer.is_part_visible(1)


def test_few_low_poly_parts_are_not_grouped(qtbot, tmp_path, robot_kol_stl, memory_keyring):
    # Robot kolundaki 12 üçgenlik kutular gerçek parçalardır, gruplanmamalı
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, robot_kol_stl)
    assert win.parts_panel.table.rowCount() == 4


# ------------------------------------- küçük parça ölçütü üçgen değil boyut
def test_large_low_poly_part_not_grouped(qtbot, tmp_path, plaka_ve_kupler_stl, memory_keyring):
    win = _window(qtbot, tmp_path)
    assert _load(qtbot, win, plaka_ve_kupler_stl, timeout=30000)
    assert len(win.parts) == 3001
    table = win.parts_panel.table
    assert table.rowCount() == 2
    assert table.item(0, 0).text() == "Parça 1"
    assert table.item(0, 3).text() == "50.0 × 50.0 × 5.0"
    assert table.item(1, 0).text() == "Küçük parçalar (3000)"


def test_small_part_ratio_setting_and_old_field_ignored(tmp_path):
    import json

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"small_part_faces": 50, "ollama_base_url": "http://x:1"}))
    s = SettingsStore(path).load()
    assert s.small_part_ratio_pct == 2.0 and s.ollama_base_url == "http://x:1"
    assert not hasattr(s, "small_part_faces")
    s.small_part_ratio_pct = 5.0
    SettingsStore(path).save(s)
    data = json.loads(path.read_text())
    assert data["small_part_ratio_pct"] == 5.0 and "small_part_faces" not in data
    path.write_text(json.dumps({"small_part_ratio_pct": -3}))
    assert SettingsStore(path).load().small_part_ratio_pct == 2.0
