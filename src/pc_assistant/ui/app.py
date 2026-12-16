"""Punto de entrada de la aplicación de escritorio (System Tray + Chat Rápido)."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from pc_assistant.config import get_settings
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.tray import AssistantTray


def run_desktop_app(start_minimized: bool = False) -> int:
    """Inicia la app de escritorio con icono en la bandeja del sistema."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("PC Assistant")
    app.setQuitOnLastWindowClosed(False)

    settings = get_settings()
    policy = PolicyEngine(auto_execute_safe=settings.auto_clean_safe_temp)

    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    window = MainWindow(settings=settings, policy=policy, minimize_to_tray=tray_available)
    tray = AssistantTray(window=window, app=app)
    if tray_available:
        tray.show()

    window.start_monitoring()
    if not start_minimized:
        window.show()
        if not window.chat_engine.is_ai_ready():
            QTimer.singleShot(350, window.open_env_check_dialog)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_desktop_app())
