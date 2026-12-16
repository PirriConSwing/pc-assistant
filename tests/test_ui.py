"""Pruebas headless (offscreen) para la app de escritorio PySide6 v0.2."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.actions import StartupApp
from pc_assistant.config import Settings
from pc_assistant.monitor import DiskInfo, ProcessInfo, SystemSnapshot
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.tray import AssistantTray, create_tray_icon


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_main_window_v02_renders_gauges_startup_table_and_chat_bubbles() -> None:
    app = _get_app()
    settings = Settings()
    policy = PolicyEngine(auto_execute_safe=True)

    window = MainWindow(settings=settings, policy=policy, minimize_to_tray=False)
    tray = AssistantTray(window=window, app=app)

    snap = SystemSnapshot(
        cpu_percent=22.5,
        cpu_cores_logical=12,
        cpu_cores_physical=6,
        ram_total_gb=16.0,
        ram_used_gb=8.0,
        ram_available_gb=8.0,
        ram_percent=50.0,
        disks=[DiskInfo("C:", "C:\\", 220.0, 110.0, 110.0, 50.0)],
        top_memory_processes=[ProcessInfo(1234, "chrome.exe", 1.2, 420.0, 2.6)],
        alerts=[],
    )

    window._on_snapshot(snap)

    assert window.cpu_gauge.value == 22.5
    assert window.ram_gauge.value == 50.0
    assert window.disk_gauge.value == 50.0
    assert window.proc_table.rowCount() == 1
    assert window.proc_table.item(0, 0).text() == "chrome.exe"
    assert "CPU: 22.5%" in tray.toolTip()
    assert not create_tray_icon().isNull()

    # Pestaña de Inicio de Windows con botones activar/desactivar
    window.refresh_startup_apps(
        [
            StartupApp("Discord", '"C:\\Discord.exe"', "HKCU\\Run", enabled=True),
            StartupApp("Spotify", '"C:\\Spotify.exe"', "HKCU\\Run", enabled=False),
        ]
    )
    assert window.startup_table.rowCount() == 2
    assert window.startup_table.item(0, 1).text() == "Activa"
    assert window.startup_table.item(1, 1).text() == "Desactivada"

    # Burbujas de chat diferenciadas
    initial_count = window.chat_feed.message_count
    window.chat_feed.add_message("Tú", "Hola", is_user=True)
    window.chat_feed.add_message("PC Assistant", "Respuesta", is_user=False)
    assert window.chat_feed.message_count == initial_count + 2

    window.prepare_for_quit()
