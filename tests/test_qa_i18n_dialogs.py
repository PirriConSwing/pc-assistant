"""Puerta QA automatizada anti-fugas de idioma en todas las ventanas modales."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QWidget

from pc_assistant.config import Settings
from pc_assistant.i18n import get_language, set_language
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.env_check_dialog import EnvironmentCheckDialog
from pc_assistant.ui.main_window import AIConfigDialog, MainWindow
from pc_assistant.ui.network_tab import RouterConfigDialog
from pc_assistant.ui.presets_tab import PresetWizardDialog
from pc_assistant.ui.specs_dialog import SystemSpecsDialog
from pc_assistant.ui.update_dialog import UpdateDialog
from pc_assistant.updater import UpdateInfo

FORBIDDEN_SPANISH_IN_EN = (
    "Configurar",
    "Especificaciones",
    "Todo listo",
    "Faltan ajustes",
    "Guardar",
    "Cerrar",
    "Cancelar",
    "Probar conexión",
    "Volver a comprobar",
    "Guía rápida",
    "Procesador:",
    "Gráfica(s):",
    "Tu plan:",
    "Proveedor IA:",
    "Versión actual:",
    "Contraseña:",
    "Copiar resumen",
    "Continuar",
    "Mostrar",
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _collect_widget_texts(root: QWidget) -> list[str]:
    texts = [root.windowTitle()]
    for lbl in root.findChildren(QLabel):
        texts.append(lbl.text())
    for btn in root.findChildren(QPushButton):
        texts.append(btn.text())
    for combo in root.findChildren(QComboBox):
        for i in range(combo.count()):
            texts.append(combo.itemText(i))
    return [t for t in texts if t]


def _sample_specs() -> dict[str, object]:
    return {
        "hostname": "QA-PC",
        "os": "Windows 11",
        "arch": "AMD64",
        "cpu_name": "Sample CPU",
        "cpu_physical": 6,
        "cpu_logical": 12,
        "ram_total_gb": 16.0,
        "gpus": ["NVIDIA RTX 2060"],
        "disks": ["C:\\ 100/200 GB"],
        "adapters": ["Ethernet — 1 Gbps"],
        "active_ip": "192.168.1.50",
        "gateway_ip": "192.168.1.1",
        "dns_servers": ["1.1.1.1"],
        "thermal_tools": ["ThrottleStop.exe"],
        "protected_count": 17,
        "data_dir": "C:\\Data",
        "ai_provider": "gemini",
        "ai_model": "gemini-3.5-flash-lite",
        "app_language": "en",
        "app_theme": "purple_orange",
        "router_saved": False,
    }


def test_all_modal_dialogs_have_zero_spanish_leaks_in_english() -> None:
    _get_app()
    prev = get_language()
    en_settings = Settings(app_language="en", ai_provider="gemini", gemini_api_key="test-key")
    window = MainWindow(settings=en_settings, policy=PolicyEngine(True), minimize_to_tray=False)
    try:
        set_language("en")

        specs_dlg = SystemSpecsDialog(main_window=window, auto_load=False)
        specs_dlg.render_specs(_sample_specs())

        env_dlg = EnvironmentCheckDialog(main_window=window)
        ai_dlg = AIConfigDialog(settings=en_settings)
        upd_dlg = UpdateDialog(
            info=UpdateInfo("0.11.0", "0.12.0", True, "https://example.com", "https://example.com/a.zip", "a.zip", "Notes")
        )
        rtr_dlg = RouterConfigDialog(gateway_ip="192.168.1.1")
        preset_dlg = PresetWizardDialog(settings=en_settings, policy=PolicyEngine(True), wizard=True)

        for dlg in (specs_dlg, env_dlg, ai_dlg, upd_dlg, rtr_dlg, preset_dlg):
            all_text = "\n".join(_collect_widget_texts(dlg))
            for bad in FORBIDDEN_SPANISH_IN_EN:
                assert bad not in all_text, f"Spanish leak {bad!r} in {type(dlg).__name__}"
    finally:
        set_language(prev)
        window.prepare_for_quit()


def test_all_modal_dialogs_render_catalan_correctly() -> None:
    _get_app()
    prev = get_language()
    ca_settings = Settings(app_language="ca", ai_provider="gemini", gemini_api_key="test-key")
    window = MainWindow(settings=ca_settings, policy=PolicyEngine(True), minimize_to_tray=False)
    try:
        set_language("ca")

        specs_dlg = SystemSpecsDialog(main_window=window, auto_load=False)
        specs_dlg.render_specs(_sample_specs())
        assert "Especificacions" in specs_dlg.windowTitle()

        env_dlg = EnvironmentCheckDialog(main_window=window)
        assert "Estat de l'Entorn" in env_dlg.windowTitle()
        assert "Tot llest" in env_dlg.summary_banner.text()

        ai_dlg = AIConfigDialog(settings=ca_settings)
        assert "Configurar IA i Pla" in ai_dlg.windowTitle()

        rtr_dlg = RouterConfigDialog(gateway_ip="192.168.1.1")
        assert "Configurar accés segur al router" in rtr_dlg.windowTitle()

        preset_dlg = PresetWizardDialog(settings=ca_settings, policy=PolicyEngine(True), wizard=True)
        assert "Assistent de Preset Personalitzat" in preset_dlg.windowTitle()
    finally:
        set_language(prev)
        window.prepare_for_quit()
