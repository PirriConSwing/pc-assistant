"""Pruebas QA para el sistema unificado de botones, estados visuales y micro-hints al hacer hover."""

from __future__ import annotations

import os
import re

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication

from pc_assistant.config import Settings
from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.main_window import MainWindow
from pc_assistant.ui.themes import THEMES, build_stylesheet


def _app() -> QApplication:
    inst = QApplication.instance()
    return inst if isinstance(inst, QApplication) else QApplication([])


def test_themes_buttons_and_tabs_have_distinct_states() -> None:
    """Verifica en los 6 temas que pestañas usan borde/pill y botones son neutros en reposo."""
    for key, palette in THEMES.items():
        qss = build_stylesheet(palette)

        tab_selected = re.search(r"QTabBar::tab:selected\s*\{([^}]*)\}", qss)
        assert tab_selected is not None, f"Falta QTabBar::tab:selected en {key}"
        assert f"background-color: {palette.accent};" not in tab_selected.group(1)
        assert f"border: 2px solid {palette.accent};" in tab_selected.group(1)

        base_btn = re.search(r"QPushButton\s*\{([^}]*)\}", qss)
        assert base_btn is not None, f"Falta QPushButton base en {key}"
        assert f"background-color: {palette.accent};" not in base_btn.group(1)
        assert f"background-color: {palette.card};" in base_btn.group(1)

        for selector in (
            "QPushButton:hover",
            "QPushButton:pressed",
            "QPushButton:checked",
            "QPushButton#primaryBtn",
            "QPushButton#primaryBtn:hover",
            "QToolTip",
        ):
            assert selector in qss, f"Falta selector {selector} en tema {key}"


def test_primary_cta_and_hover_hints_on_main_window() -> None:
    """Comprueba jerarquía primaryBtn, PointingHandCursor y micro-hint en barra de estado."""
    _app()
    win = MainWindow(settings=Settings(), policy=PolicyEngine(), minimize_to_tray=False)
    try:
        assert win.services_tab.btn_apply_safe.objectName() == "primaryBtn"
        assert win.services_tab.btn_analyze.objectName() != "primaryBtn"
        assert win.btn_clean.objectName() == "primaryBtn"
        assert win.btn_send.objectName() == "primaryBtn"
        assert win.network_tab.btn_refresh_net.objectName() == "primaryBtn"
        assert win.btn_specs.cursor().shape() == Qt.CursorShape.PointingHandCursor

        prev_status = win.status_bar_label.text()
        QCoreApplication.sendEvent(win.btn_specs, QEvent(QEvent.Type.Enter))
        hint_text = win.status_bar_label.text()
        assert hint_text.startswith("ℹ ")
        assert len(hint_text) > 5

        QCoreApplication.sendEvent(win.btn_specs, QEvent(QEvent.Type.Leave))
        assert win.status_bar_label.text() == prev_status

        # Si una acción cambia la barra de estado durante el hover, Leave no debe pisarla
        QCoreApplication.sendEvent(win.btn_specs, QEvent(QEvent.Type.Enter))
        assert win.status_bar_label.text().startswith("ℹ ")
        win.status_bar_label.setText("Acción completada correctamente.")
        QCoreApplication.sendEvent(win.btn_specs, QEvent(QEvent.Type.Leave))
        assert win.status_bar_label.text() == "Acción completada correctamente."
    finally:
        win.prepare_for_quit()
        win.deleteLater()
