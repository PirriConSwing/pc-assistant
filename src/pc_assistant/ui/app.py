"""Punto de entrada de la aplicación de escritorio (System Tray + Chat Rápido)."""

from __future__ import annotations

import argparse
import ctypes
import json
from pathlib import Path
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from pc_assistant.config import get_settings
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.tray import AssistantTray, create_tray_icon


def run_desktop_app(start_minimized: bool = False) -> int:
    """Inicia la app de escritorio con icono en la bandeja del sistema."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PirriDev.PCAssistant.Desktop")
    except Exception:
        pass

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("PC Assistant")
    app.setQuitOnLastWindowClosed(False)
    app_icon = create_tray_icon()
    app.setWindowIcon(app_icon)

    settings = get_settings()
    policy = PolicyEngine(auto_execute_safe=settings.auto_clean_safe_temp)

    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    window = MainWindow(settings=settings, policy=policy, minimize_to_tray=tray_available)
    window.setWindowIcon(app_icon)
    tray = AssistantTray(window=window, app=app)
    if tray_available:
        tray.show()

    window.start_monitoring()
    if not start_minimized:
        window.show()
        if not window.chat_engine.is_ai_ready():
            QTimer.singleShot(350, window.open_env_check_dialog)

    return app.exec()


def _maybe_run_storage_scan_cli(argv: list[str]) -> int | None:
    """Ejecuta el subproceso elevado --scan-storage sin arrancar Qt si se solicita."""
    if "--scan-storage" not in argv:
        return None
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--scan-storage", required=True)
    parser.add_argument("--out", required=True)
    parsed, _unknown = parser.parse_known_args(argv)

    from pc_assistant.storage_analyzer import scan_directory_tree, storage_node_to_dict

    node = scan_directory_tree(parsed.scan_storage, max_depth=3, max_children_per_node=60)
    out_path = Path(parsed.out)
    out_path.write_text(json.dumps(storage_node_to_dict(node), ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    cli_exit = _maybe_run_storage_scan_cli(sys.argv[1:])
    if cli_exit is not None:
        raise SystemExit(cli_exit)
    raise SystemExit(run_desktop_app())
