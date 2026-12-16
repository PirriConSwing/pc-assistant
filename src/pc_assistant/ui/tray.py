"""Icono y menú contextual en la bandeja del sistema (System Tray) de Windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from pc_assistant.monitor import SystemSnapshot
from pc_assistant.ui.main_window import MainWindow


def create_tray_icon(bg_hex: str = "#211538", accent_hex: str = "#ffb36b") -> QIcon:
    """Genera un icono multi-resolución redondeado para barra de tareas, ventana y bandeja."""
    base_size = 256
    base = QPixmap(base_size, base_size)
    base.fill(Qt.GlobalColor.transparent)

    painter = QPainter(base)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(bg_hex))
    painter.setPen(QPen(QColor(accent_hex), 12))
    painter.drawRoundedRect(16, 16, 224, 224, 72, 72)

    painter.setPen(QColor(accent_hex))
    font = QFont("Segoe UI Variable Display", 88, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(base.rect(), Qt.AlignmentFlag.AlignCenter, "PC")
    painter.end()

    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        scaled = base.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        icon.addPixmap(scaled)
    return icon


class AssistantTray(QSystemTrayIcon):
    """Controlador de bandeja del sistema conectado a la ventana principal."""

    def __init__(self, window: MainWindow, app: QApplication) -> None:
        super().__init__(create_tray_icon(), parent=window)
        self.window = window
        self.app = app

        self.setToolTip("PC Assistant — Iniciando monitoreo...")

        menu = QMenu()

        act_dashboard = QAction("Abrir panel del sistema", menu)
        act_dashboard.triggered.connect(lambda: self.window.open_tab(0))
        menu.addAction(act_dashboard)

        act_startup = QAction("Inicio de Windows", menu)
        act_startup.triggered.connect(lambda: self.window.open_tab(1))
        menu.addAction(act_startup)

        act_network = QAction("Gestor de Red", menu)
        act_network.triggered.connect(lambda: self.window.open_tab(2))
        menu.addAction(act_network)

        act_integrity = QAction("Integridad de Windows", menu)
        act_integrity.triggered.connect(lambda: self.window.open_tab(3))
        menu.addAction(act_integrity)

        act_chat = QAction("Abrir chat rápido", menu)
        act_chat.triggered.connect(self.window.open_chat_drawer)
        menu.addAction(act_chat)

        menu.addSeparator()

        act_clean = QAction("Limpiar temporales seguros", menu)
        act_clean.triggered.connect(lambda: self.window.run_cleanup(dry_run=False))
        menu.addAction(act_clean)

        menu.addSeparator()

        act_quit = QAction("Salir", menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

        self.window.snapshot_updated.connect(self._update_tooltip)
        self.window.cleanup_finished.connect(self._notify_cleanup)
        self.window.quit_requested.connect(self._quit_app)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.window.isVisible():
                self.window.hide()
            else:
                self.window.open_tab(0)

    def _update_tooltip(self, snap: SystemSnapshot) -> None:
        status = "ALERTA" if snap.alerts else "OK"
        self.setToolTip(
            f"PC Assistant [{status}]\n"
            f"CPU: {snap.cpu_percent}% | RAM: {snap.ram_percent}%"
        )

    def _notify_cleanup(self, message: str) -> None:
        if self.isSystemTrayAvailable():
            self.showMessage("PC Assistant", message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def _quit_app(self) -> None:
        self.hide()
        self.window.prepare_for_quit()
        self.app.quit()
