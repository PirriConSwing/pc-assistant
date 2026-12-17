"""Pruebas unitarias y headless UI para el sistema de actualización en 1 clic."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.config import Settings
from pc_assistant.i18n import get_language, set_language
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.update_dialog import UpdateDialog
from pc_assistant.updater import (
    UpdateInfo,
    build_portable_updater_script,
    check_for_updates,
    is_newer_version,
    parse_semver,
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_parse_semver_and_is_newer_version() -> None:
    assert parse_semver("v0.11.0") == (0, 11, 0)
    assert parse_semver("0.10.2") == (0, 10, 2)
    assert is_newer_version("v0.11.0", "0.10.0") is True
    assert is_newer_version("0.10.0", "0.10.0") is False
    assert is_newer_version("0.9.1", "0.10.0") is False


def test_check_for_updates_parses_github_release(monkeypatch) -> None:
    class _FakeResp:
        status_code = 200

        @staticmethod
        def json():
            return {
                "tag_name": "v0.12.0",
                "html_url": "https://github.com/PirriConSwing/pc-assistant/releases/tag/v0.12.0",
                "body": "- Nueva mejora de prueba",
                "assets": [
                    {
                        "name": "PC-Assistant-v0.12.0-Portable.zip",
                        "browser_download_url": "https://example.com/PC-Assistant-v0.12.0-Portable.zip",
                    }
                ],
            }

    monkeypatch.setattr("pc_assistant.updater.requests.get", lambda *a, **kw: _FakeResp())
    info = check_for_updates(current_version="0.11.0")

    assert info is not None
    assert info.has_update is True
    assert info.latest_version == "0.12.0"
    assert info.asset_name == "PC-Assistant-v0.12.0-Portable.zip"
    assert "browser_download_url" not in info.download_url
    assert info.download_url.endswith(".zip")


def test_build_portable_updater_script_preserves_env_and_data(tmp_path: Path) -> None:
    script = build_portable_updater_script(
        zip_path=tmp_path / "update.zip",
        app_dir=tmp_path / "PC-Assistant",
        exe_name="PC-Assistant.exe",
        pid=4321,
    )
    assert "Where-Object { $_.Name -notin @('.env', 'data') }" in script
    assert "Stop-Process -Id $targetPid -Force" in script
    assert "Get-Process -Name 'PC-Assistant'" in script
    assert "Remove-Item -Path $dest -Recurse -Force" in script
    assert "for ($try = 0; $try -lt 6; $try++)" in script
    assert "Expand-Archive" in script
    assert "Start-Process -FilePath $exePath" in script


def test_update_dialog_headless_rendering() -> None:
    _get_app()
    info = UpdateInfo(
        current_version="0.10.0",
        latest_version="0.11.0",
        has_update=True,
        release_url="https://github.com/PirriConSwing/pc-assistant/releases/tag/v0.11.0",
        download_url="https://example.com/app.zip",
        asset_name="PC-Assistant-v0.11.0-Portable.zip",
        notes="Novedades de prueba",
    )
    dlg = UpdateDialog(info=info)
    assert "0.11.0" in dlg.windowTitle()
    assert "Novedades de prueba" in dlg.notes_view.toPlainText()
    assert dlg.progress_bar.isHidden() is True


def test_main_window_quit_for_update_emits_quit_requested() -> None:
    _get_app()
    win = MainWindow(settings=Settings(), policy=PolicyEngine(), minimize_to_tray=False)
    emitted: list[bool] = []
    win.quit_requested.connect(lambda: emitted.append(True))
    win.quit_for_update()
    assert emitted == [True]


def test_git_pull_already_up_to_date_is_localized(monkeypatch) -> None:
    _get_app()
    info = UpdateInfo(
        current_version="0.12.4",
        latest_version="0.12.4",
        has_update=False,
        release_url="https://github.com/PirriConSwing/pc-assistant/releases",
        download_url="",
        asset_name="",
        notes="",
    )
    monkeypatch.setattr("pc_assistant.ui.update_dialog.run_git_pull_update", lambda: (True, "Already up to date."))
    shown_bodies: list[str] = []
    monkeypatch.setattr(
        "pc_assistant.ui.update_dialog.QMessageBox.information",
        lambda _parent, _title, body: shown_bodies.append(body),
    )

    prev = get_language()
    try:
        for lang, expected in (
            ("es", "El código ya está actualizado"),
            ("en", "already up to date"),
            ("ca", "El codi ja està actualitzat"),
        ):
            set_language(lang)
            shown_bodies.clear()
            dlg = UpdateDialog(info=info)
            dlg._run_git_update()
            assert shown_bodies and expected in shown_bodies[0]
            dlg.deleteLater()

        # Cuando hay cambios reales, relanza y cierra automáticamente
        restarted: list[bool] = []
        dev_launched: list[bool] = []
        monkeypatch.setattr("pc_assistant.ui.update_dialog.run_git_pull_update", lambda: (True, "Fast-forward"))
        monkeypatch.setattr("pc_assistant.ui.update_dialog.launch_dev_restarter", lambda: dev_launched.append(True) or True)
        dlg2 = UpdateDialog(info=info, on_restart_requested=lambda: restarted.append(True))
        dlg2._run_git_update()
        assert dev_launched == [True]
        assert restarted == [True]
        dlg2.deleteLater()
    finally:
        set_language(prev)
