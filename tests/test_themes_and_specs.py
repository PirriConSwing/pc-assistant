"""Pruebas unitarias y headless UI para temas suaves (v0.7) y ventana de especificaciones."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.config import Settings, save_theme_setting
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.specs_dialog import SystemSpecsDialog, format_specs_markdown
from pc_assistant.ui.themes import THEMES, build_stylesheet


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_five_themes_exist_and_generate_valid_qss(tmp_path: Path) -> None:
    assert len(THEMES) == 6
    for key in ("purple_orange", "nordic_night", "serene_forest", "graphite_amber", "soft_daylight", "crimson_velvet"):
        assert key in THEMES
        qss_normal = build_stylesheet(THEMES[key], large_font=False)
        qss_large = build_stylesheet(THEMES[key], large_font=True)
        assert "font-size: 13px;" in qss_normal
        assert "font-size: 15px;" in qss_large

    env_file = tmp_path / ".env"
    save_theme_setting("nordic_night", env_path=env_file)
    assert "APP_THEME=nordic_night" in env_file.read_text(encoding="utf-8")


def test_system_specs_dialog_and_theme_switching() -> None:
    _get_app()
    window = MainWindow(Settings(), PolicyEngine(True), minimize_to_tray=False)

    assert window.theme_combo.count() == 6
    assert hasattr(window, "btn_specs")

    window.apply_theme("nordic_night")
    assert window._current_theme == "nordic_night"
    window.apply_theme("crimson_velvet")
    assert window._current_theme == "crimson_velvet"
    window.apply_theme("soft_daylight")
    assert window._current_theme == "soft_daylight"
    window.apply_theme("purple_orange")

    dlg = SystemSpecsDialog(main_window=window, auto_load=False)
    sample_specs = {
        "hostname": "TEST-PC",
        "os": "Windows 11",
        "arch": "AMD64",
        "cpu_name": "Sample CPU",
        "cpu_physical": 6,
        "cpu_logical": 12,
        "ram_total_gb": 16.0,
        "gpus": ["Sample GPU"],
        "disks": ["C:\\ 100/250 GB (150 GB libres)"],
        "adapters": ["Ethernet — Sample NIC (1 Gbps)"],
        "active_ip": "192.168.1.50",
        "gateway_ip": "192.168.1.1",
        "dns_servers": ["1.1.1.1"],
        "thermal_tools": ["ThrottleStop.exe"],
        "protected_count": 17,
        "data_dir": "C:\\Users\\Test\\AppData\\Roaming\\PC-Assistant",
        "ai_provider": "gemini",
        "ai_model": "gemini-3.5-flash-lite",
        "app_language": "auto",
        "app_theme": "purple_orange",
        "router_saved": False,
    }
    dlg.render_specs(sample_specs)
    md = format_specs_markdown(sample_specs)
    assert "Sample CPU" in md
    assert "ThrottleStop.exe" in md
    assert "Configuración de PC Assistant" in md

    window.prepare_for_quit()
