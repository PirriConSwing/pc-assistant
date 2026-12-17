"""Pruebas headless (offscreen) para la app de escritorio PySide6 v0.2."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.actions import StartupApp
from pc_assistant.config import Settings
from pc_assistant.i18n import get_language, set_language
from pc_assistant.monitor import DiskInfo, ProcessInfo, SystemSnapshot
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.env_check_dialog import EnvironmentCheckDialog
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.tray import AssistantTray, create_tray_icon
from pc_assistant.ui.widgets import render_markdown_to_html


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_main_window_v02_renders_gauges_startup_table_and_chat_bubbles() -> None:
    app = _get_app()
    settings = Settings(app_language="es")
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
    tray_icon = create_tray_icon()
    assert not tray_icon.isNull()
    assert len(tray_icon.availableSizes()) >= 4

    # Pestaña de Inicio de Windows con botones activar/desactivar
    window.refresh_startup_apps(
        [
            StartupApp("Discord", '"C:\\Discord.exe"', "HKCU\\Run", enabled=True),
            StartupApp("Spotify", '"C:\\Spotify.exe"', "HKCU\\Run", enabled=False),
        ]
    )
    assert window.startup_table.rowCount() == 2
    assert "Activa" in window.startup_table.item(0, 1).text()
    assert "Desactivada" in window.startup_table.item(1, 1).text()
    assert "22%" in window.cpu_gauge.accessibleDescription()
    assert window.minimumWidth() >= 940
    assert window.minimumHeight() >= 680

    # Burbujas de chat diferenciadas y burbuja animada de carga
    initial_count = window.chat_feed.message_count
    window.chat_feed.show_typing("Pensando")
    assert window.chat_feed._typing_container is not None
    assert window.chat_feed.message_count == initial_count
    window.chat_feed.hide_typing()
    assert window.chat_feed._typing_container is None

    # Banner animado de carga en panel principal
    assert window.dashboard_loader.isHidden() is True
    window.dashboard_loader.start("Escaneando...")
    assert window.dashboard_loader.isHidden() is False
    window.dashboard_loader.stop()
    assert window.dashboard_loader.isHidden() is True

    window.chat_feed.add_message("Tú", "Hola", is_user=True)
    window.chat_feed.add_message(
        "PC Assistant",
        "# Diagnóstico\n\n**Estado**: OK con `python`\n\n| Recurso | Uso |\n| :--- | :--- |\n| CPU | 22% |",
        is_user=False,
    )
    assert window.chat_feed.message_count == initial_count + 2
    assert window.model_combo.count() >= 1
    assert hasattr(window, "brand_logo")
    assert not window.brand_logo.emblem_label.pixmap().isNull()
    assert hasattr(window, "gpu_gauge")
    assert hasattr(window, "btn_ai_config")
    assert hasattr(window, "ai_badge")
    assert hasattr(window, "chat_composer")
    assert window.chat_composer.isAncestorOf(window.model_combo)
    assert window.chat_composer.isAncestorOf(window.btn_ai_config)
    assert window.chat_composer.isAncestorOf(window.btn_clear_chat)
    assert window.chat_composer.isAncestorOf(window.chat_input)
    assert len(window.btn_ai_config.text()) <= 10
    assert window.width() >= 940

    html = render_markdown_to_html("# Título\n\n**negrita** y `code`\n\n| A | B |\n|---|---|\n| 1 | 2 |")
    assert "<h1>" in html
    assert "<strong>negrita</strong>" in html
    assert "<code>code</code>" in html
    assert "<table>" in html

    window.clear_chat_conversation()
    assert window.chat_feed.message_count == 1

    assert hasattr(window, "quit_requested")
    assert hasattr(window, "btn_header_ai_plan")
    assert hasattr(window, "lang_combo")
    assert hasattr(window, "integrity_tab")
    assert hasattr(window, "services_tab")
    assert hasattr(window, "presets_tab")
    assert window.tabs.count() == 6
    assert window._chat_open is False
    assert window.chat_drawer.maximumWidth() == 0
    window.open_chat_drawer()
    assert window._chat_open is True
    assert "❯" in window.btn_chat_toggle.text()
    window.toggle_chat_drawer(False)
    assert window._chat_open is False

    assert window.proc_table.horizontalHeader().stretchLastSection() is False
    assert window.startup_table.horizontalHeader().stretchLastSection() is False
    assert len(window._chat_chips) >= 4

    prev_lang = get_language()
    try:
        set_language("en")
        window.apply_translations()
        assert window.tabs.tabText(0) == "System Dashboard"
        assert window.proc_table.horizontalHeaderItem(0).text() == "Process"
        assert window.startup_table.horizontalHeaderItem(0).text() == "Application"
        set_language("es")
        window.apply_translations()
        assert window.tabs.tabText(0) == "Panel del Sistema"
        assert window.proc_table.horizontalHeaderItem(0).text() == "Proceso"
    finally:
        set_language(prev_lang)
        window.apply_translations()

    window.btn_font_scale.setChecked(True)
    assert window.btn_font_scale.text() == "A-"
    window.btn_font_scale.setChecked(False)
    assert window.btn_font_scale.text() == "A+"

    window.prepare_for_quit()
    assert window._force_quit is True
    assert window._ai_pulse_timer.isActive() is False


def test_header_ai_plan_pulses_when_no_api_key_is_configured() -> None:
    _get_app()
    no_ai_settings = Settings(app_language="es", ai_provider="gemini", gemini_api_key="")
    window = MainWindow(settings=no_ai_settings, policy=PolicyEngine(True), minimize_to_tray=False)

    assert "Sin IA" in window.ai_badge.text()
    assert "Activar Plan IA" in window.btn_header_ai_plan.text()
    assert "Entorno" in window.btn_env_check.text()
    assert window._ai_pulse_timer.isActive() is True

    dlg = EnvironmentCheckDialog(main_window=window)
    assert "Faltan ajustes recomendados" in dlg.summary_banner.text()
    assert len(dlg.build_checks()) == 5

    window.prepare_for_quit()
    assert window._ai_pulse_timer.isActive() is False


def test_environment_check_dialog_shows_all_ready_when_ai_configured() -> None:
    _get_app()
    ready_settings = Settings(app_language="es", ai_provider="gemini", gemini_api_key="test-key")
    window = MainWindow(settings=ready_settings, policy=PolicyEngine(True), minimize_to_tray=False)

    dlg = EnvironmentCheckDialog(main_window=window)
    assert "Todo listo" in dlg.summary_banner.text()
    window.prepare_for_quit()


def test_main_window_starts_fully_translated_when_english_configured() -> None:
    _get_app()
    en_settings = Settings(app_language="en", ai_provider="gemini", gemini_api_key="test-key")
    window = MainWindow(settings=en_settings, policy=PolicyEngine(True), minimize_to_tray=False)
    try:
        assert "Optimizer" in window.windowTitle()
        assert window.btn_refresh.text() == "Refresh"
        assert "Windows Startup:" in window.status_bar_label.text() or window.status_bar_label.text() == "Ready."
        assert window.services_tab.services_table.horizontalHeaderItem(0).text() == "Service"
        assert window._chat_chips[0].text() == "PC Status"
    finally:
        set_language("es")
        window.prepare_for_quit()


def test_chat_feed_long_markdown_has_no_extra_bottom_space() -> None:
    app = _get_app()
    from pc_assistant.ui.widgets import ChatFeed, MarkdownBubbleBody

    feed = ChatFeed()
    feed.resize(400, 600)
    feed.show()
    long_md = (
        "# Informe Extendido\n\n"
        + "\n\n".join(
            f"Párrafo {i}: detalle completo de optimización de procesos, memoria RAM y servicios en Windows."
            for i in range(1, 7)
        )
        + "\n\n- Punto uno\n- Punto dos\n- Punto tres\n\n"
        "| Elemento | Estado |\n| :--- | :--- |\n| CPU | OK |\n| Disco | Saludable |\n"
    )
    feed.add_message("PC Assistant", long_md, is_user=False)

    bodies = feed.findChildren(MarkdownBubbleBody)
    assert len(bodies) == 1
    body = bodies[0]
    body._sync_height()
    doc_h = int(body.document().documentLayout().documentSize().height())
    assert abs(body.height() - doc_h) <= 16
    feed.close()
    feed.deleteLater()
