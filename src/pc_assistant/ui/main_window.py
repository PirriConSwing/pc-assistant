"""Ventana principal de escritorio: morado oscuro, naranja claro, radiales, inicio y chat."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.actions import (
    StartupApp,
    execute_toggle_startup_app,
    list_startup_apps,
    plan_toggle_startup_app,
)
from pc_assistant.ai.engine import HybridAssistantEngine
from pc_assistant.chat_local import ChatResponse, execute_confirmed_plan
from pc_assistant.cleaner import CleanupResult
from pc_assistant.config import Settings
from pc_assistant.monitor import SystemSnapshot
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.ui.widgets import ChatFeed, RadialGauge
from pc_assistant.ui.workers import ChatWorker, CleanupWorker, MetricsWorker

PURPLE_ORANGE_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #120d1d;
    color: #f3ecff;
    font-family: "Segoe UI Variable Text", "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #352457;
    border-radius: 18px;
    background-color: #181128;
    padding: 4px;
}
QTabBar::tab {
    background-color: #1d1430;
    color: #b7a6dc;
    padding: 9px 20px;
    border-radius: 12px;
    margin-right: 6px;
    margin-bottom: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #ffb36b;
    color: #180f28;
    font-weight: 700;
}
QTabBar::tab:hover:!selected {
    background-color: #291c45;
    color: #fff3e6;
}
QPushButton {
    background-color: #ffb36b;
    color: #180f28;
    border: none;
    border-radius: 12px;
    padding: 9px 16px;
    font-weight: 700;
}
QPushButton:hover {
    background-color: #ffc48a;
}
QPushButton:disabled {
    background-color: #2f2347;
    color: #7c6c9e;
}
QPushButton#secondaryBtn {
    background-color: #24193b;
    color: #f3ecff;
    border: 1px solid #3e2c64;
    font-weight: 600;
}
QPushButton#secondaryBtn:hover {
    background-color: #312250;
    border-color: #ffb36b;
}
QPushButton#chipBtn {
    background-color: #221738;
    color: #ffd8b3;
    border: 1px solid #432f6b;
    border-radius: 14px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#chipBtn:hover {
    background-color: #322154;
    border-color: #ffb36b;
}
QPushButton#disableBtn {
    background-color: #3b1e36;
    color: #ffb3b3;
    border: 1px solid #6b2e56;
    border-radius: 10px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#disableBtn:hover {
    background-color: #54284b;
}
QPushButton#enableBtn {
    background-color: #233329;
    color: #a7f3d0;
    border: 1px solid #2f5c43;
    border-radius: 10px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#enableBtn:hover {
    background-color: #2d4737;
}
QTableWidget {
    background-color: #140e22;
    border: 1px solid #352457;
    border-radius: 14px;
    gridline-color: #261940;
    color: #f3ecff;
    padding: 4px;
    selection-background-color: #352457;
}
QHeaderView::section {
    background-color: #201636;
    color: #ffd8b3;
    padding: 8px;
    border: none;
    border-radius: 8px;
    font-weight: 700;
}
QLineEdit {
    background-color: #140e22;
    border: 1px solid #3c2a60;
    border-radius: 14px;
    color: #f8f5ff;
    padding: 10px 14px;
    font-size: 13.5px;
}
QLineEdit:focus {
    border: 1.5px solid #ffb36b;
}
QWidget#chatContainer {
    background-color: #130d20;
    border-radius: 14px;
}
QFrame#userBubble {
    background-color: #ffb36b;
    border-radius: 16px;
    border-bottom-right-radius: 4px;
}
QLabel#userSender {
    background: transparent;
    color: #2b173f;
    font-size: 11px;
    font-weight: 700;
}
QLabel#userBody {
    background: transparent;
    color: #160e24;
    font-size: 13.5px;
    font-weight: 500;
}
QFrame#assistantBubble {
    background-color: #221738;
    border: 1px solid #3f2d63;
    border-radius: 16px;
    border-bottom-left-radius: 4px;
}
QLabel#assistantSender {
    background: transparent;
    color: #ffb36b;
    font-size: 11px;
    font-weight: 700;
}
QLabel#assistantBody {
    background: transparent;
    color: #f4eeff;
    font-size: 13.5px;
}
QScrollBar:vertical {
    background: #140e22;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #3d2b63;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #ffb36b;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


class MainWindow(QMainWindow):
    """Ventana principal de pc-assistant con Panel, Inicio de Windows y Chat Rápido."""

    snapshot_updated = Signal(object)
    cleanup_finished = Signal(str)

    def __init__(
        self,
        settings: Settings,
        policy: PolicyEngine,
        minimize_to_tray: bool = True,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.policy = policy
        self.chat_engine = HybridAssistantEngine(settings=settings, policy=policy)
        self.minimize_to_tray = minimize_to_tray
        self._force_quit = False
        self._workers: list[object] = []

        self.setWindowTitle("PC Assistant — Optimizador y Asistente Personal")
        self.resize(900, 650)
        self.setStyleSheet(PURPLE_ORANGE_STYLESHEET)

        self._build_ui()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(5000)
        self._refresh_timer.timeout.connect(self.refresh_metrics)

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(12)

        top_bar = QHBoxLayout()
        header = QLabel("PC Assistant")
        header.setStyleSheet("font-size: 20px; font-weight: 800; color: #ffd8b3;")
        badge_text = (
            f"Gemini activo · {self.settings.ai_model}"
            if self.chat_engine.is_ai_ready()
            else "Modo local"
        )
        badge = QLabel(badge_text)
        badge.setStyleSheet(
            "background-color: #24193b; color: #ffb36b; border: 1px solid #3f2d63; "
            "border-radius: 12px; padding: 4px 12px; font-size: 12px; font-weight: 600;"
        )
        top_bar.addWidget(header)
        top_bar.addStretch(1)
        top_bar.addWidget(badge)
        root_layout.addLayout(top_bar)

        self.status_bar_label = QLabel("Listo.")
        self.status_bar_label.setStyleSheet("color: #a998cc; font-size: 12px;")

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dashboard_tab(), "Panel del Sistema")
        self.tabs.addTab(self._build_startup_tab(), "Inicio de Windows")
        self.tabs.addTab(self._build_chat_tab(), "Chat Rápido")
        root_layout.addWidget(self.tabs)

        root_layout.addWidget(self.status_bar_label)

        self.setCentralWidget(central)

    def _build_dashboard_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        gauges_row = QHBoxLayout()
        gauges_row.setSpacing(14)
        self.cpu_gauge = RadialGauge("CPU", alert_threshold=self.settings.cpu_alert_threshold)
        self.ram_gauge = RadialGauge("Memoria RAM", alert_threshold=self.settings.ram_alert_threshold)
        self.disk_gauge = RadialGauge("Disco C:", alert_threshold=self.settings.disk_alert_threshold)
        gauges_row.addWidget(self.cpu_gauge)
        gauges_row.addWidget(self.ram_gauge)
        gauges_row.addWidget(self.disk_gauge)
        layout.addLayout(gauges_row)

        self.alert_label = QLabel("Estado: comprobando métricas...")
        self.alert_label.setStyleSheet(
            "background-color: #1f1633; color: #a7f3d0; border-radius: 12px; "
            "padding: 8px 14px; font-weight: 600;"
        )
        layout.addWidget(self.alert_label)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)
        self.btn_refresh = QPushButton("Actualizar")
        self.btn_refresh.setObjectName("secondaryBtn")
        self.btn_refresh.clicked.connect(self.refresh_metrics)

        self.btn_dry_clean = QPushButton("Vista previa limpieza")
        self.btn_dry_clean.setObjectName("secondaryBtn")
        self.btn_dry_clean.clicked.connect(lambda: self.run_cleanup(dry_run=True))

        self.btn_clean = QPushButton("Limpiar temporales")
        self.btn_clean.clicked.connect(lambda: self.run_cleanup(dry_run=False))

        self.btn_optimize = QPushButton("Optimizar apps y sugerencias")
        self.btn_optimize.setObjectName("secondaryBtn")
        self.btn_optimize.clicked.connect(self.ask_software_optimization)

        actions_row.addWidget(self.btn_refresh)
        actions_row.addWidget(self.btn_dry_clean)
        actions_row.addWidget(self.btn_clean)
        actions_row.addWidget(self.btn_optimize)
        layout.addLayout(actions_row)

        proc_title = QLabel("Top procesos por consumo de RAM")
        proc_title.setStyleSheet("font-weight: 700; color: #ffd8b3; margin-top: 2px;")
        layout.addWidget(proc_title)

        self.proc_table = QTableWidget(0, 4)
        self.proc_table.setHorizontalHeaderLabels(["Proceso", "PID", "RAM (MB)", "RAM (%)"])
        self.proc_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.proc_table.verticalHeader().setVisible(False)
        self.proc_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.proc_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.proc_table)

        return page

    def _build_startup_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        info = QLabel(
            "Activa o desactiva aplicaciones del inicio de Windows una por una "
            "(cambio seguro y reversible, sincronizado con el Administrador de tareas)."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #c7b8e8;")

        btn_reload = QPushButton("Recargar lista")
        btn_reload.setObjectName("secondaryBtn")
        btn_reload.clicked.connect(self.refresh_startup_apps)

        top_row.addWidget(info, 1)
        top_row.addWidget(btn_reload)
        layout.addLayout(top_row)

        self.startup_table = QTableWidget(0, 4)
        self.startup_table.setHorizontalHeaderLabels(["Aplicación", "Estado", "Comando", "Acción"])
        self.startup_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.startup_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.startup_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.startup_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.startup_table.verticalHeader().setVisible(False)
        self.startup_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.startup_table)

        self.refresh_startup_apps()
        return page

    def _build_chat_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        chips_row = QHBoxLayout()
        chips_row.setSpacing(8)
        quick_prompts = [
            ("Optimizar Chrome y Discord", "Analiza mis apps activas y dime cómo reducir el consumo de Chrome y Discord y si hay alternativas más ligeras."),
            ("Optimizar para juegos", "Dame ajustes concretos para que mis juegos rindan mejor y consuman lo mínimo respetando mi undervolt."),
            ("Alternativas más ligeras", "¿Qué aplicaciones de las que uso tienen alternativas más ligeras que hagan lo mismo con menos RAM?"),
            ("Estado del PC", "estado"),
        ]
        for label, prompt in quick_prompts:
            chip = QPushButton(label)
            chip.setObjectName("chipBtn")
            chip.clicked.connect(lambda _checked=False, p=prompt: self.send_preset_message(p))
            chips_row.addWidget(chip)
        chips_row.addStretch(1)
        layout.addLayout(chips_row)

        self.chat_feed = ChatFeed()
        self.chat_feed.add_message(
            "PC Assistant",
            "Hola. Pregúntame cómo optimizar juegos, Discord, Chrome o cualquier app de tu PC, "
            "pídeme alternativas más ligeras o usa acciones rápidas como 'estado', 'limpiar' u 'organizar <ruta>'.",
            is_user=False,
        )
        layout.addWidget(self.chat_feed, 1)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Escribe tu pregunta o comando aquí...")
        self.chat_input.returnPressed.connect(self.send_chat_message)

        self.btn_send = QPushButton("Enviar")
        self.btn_send.clicked.connect(self.send_chat_message)

        input_row.addWidget(self.chat_input, 1)
        input_row.addWidget(self.btn_send)
        layout.addLayout(input_row)

        return page

    def start_monitoring(self) -> None:
        self.refresh_metrics()
        self._refresh_timer.start()

    def stop_monitoring(self) -> None:
        self._refresh_timer.stop()

    def open_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if index == 1:
            self.refresh_startup_apps()
        elif index == 2:
            self.chat_input.setFocus()

    def _track_worker(self, worker: object) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)  # type: ignore[attr-defined]

    def refresh_metrics(self) -> None:
        worker = MetricsWorker(self.settings, top_n=8)
        worker.finished_snapshot.connect(self._on_snapshot)
        worker.failed.connect(lambda err: self.status_bar_label.setText(f"Error al leer métricas: {err}"))
        self._track_worker(worker)
        worker.start()

    def _on_snapshot(self, snap: SystemSnapshot) -> None:
        self.cpu_gauge.set_metrics(snap.cpu_percent, f"{snap.cpu_cores_physical}F / {snap.cpu_cores_logical}L")
        self.ram_gauge.set_metrics(snap.ram_percent, f"{snap.ram_used_gb} / {snap.ram_total_gb} GB")

        if snap.disks:
            main_disk = snap.disks[0]
            self.disk_gauge.set_metrics(main_disk.percent, f"{main_disk.free_gb} GB libres")

        if snap.alerts:
            self.alert_label.setText("Alertas: " + "  ·  ".join(snap.alerts))
            self.alert_label.setStyleSheet(
                "background-color: #361a2d; color: #ff9999; border: 1px solid #6e2c4a; "
                "border-radius: 12px; padding: 8px 14px; font-weight: 600;"
            )
        else:
            self.alert_label.setText("Estado: sistema saludable (sin alertas)")
            self.alert_label.setStyleSheet(
                "background-color: #1f1633; color: #a7f3d0; border: 1px solid #352457; "
                "border-radius: 12px; padding: 8px 14px; font-weight: 600;"
            )

        self.proc_table.setRowCount(len(snap.top_memory_processes))
        for row, proc in enumerate(snap.top_memory_processes):
            self.proc_table.setItem(row, 0, QTableWidgetItem(proc.name))
            self.proc_table.setItem(row, 1, QTableWidgetItem(str(proc.pid)))
            self.proc_table.setItem(row, 2, QTableWidgetItem(f"{proc.memory_mb:.1f}"))
            self.proc_table.setItem(row, 3, QTableWidgetItem(f"{proc.memory_percent:.1f}%"))

        self.status_bar_label.setText("Métricas actualizadas.")
        self.snapshot_updated.emit(snap)

    def refresh_startup_apps(self, apps: list[StartupApp] | None = None) -> None:
        """Recarga la tabla interactiva de aplicaciones al inicio de Windows."""
        items = apps if apps is not None else list_startup_apps()
        self.startup_table.setRowCount(len(items))
        for row, app in enumerate(items):
            self.startup_table.setRowHeight(row, 42)
            self.startup_table.setItem(row, 0, QTableWidgetItem(app.name))
            status_item = QTableWidgetItem("Activa" if app.enabled else "Desactivada")
            self.startup_table.setItem(row, 1, status_item)
            self.startup_table.setItem(row, 2, QTableWidgetItem(app.command))

            btn = QPushButton("Desactivar" if app.enabled else "Activar")
            btn.setObjectName("disableBtn" if app.enabled else "enableBtn")
            target_enable = not app.enabled
            btn.clicked.connect(
                lambda _checked=False, name=app.name, en=target_enable: self.toggle_startup_app(name, en)
            )
            self.startup_table.setCellWidget(row, 3, btn)

        self.status_bar_label.setText(f"Inicio de Windows: {len(items)} aplicación(es) detectada(s).")

    def toggle_startup_app(self, app_name: str, enable: bool) -> None:
        """Solicita confirmación y activa/desactiva una app al inicio de Windows."""
        plan = plan_toggle_startup_app(app_name=app_name, enable=enable, policy_engine=self.policy)
        if plan.risk_level == RiskLevel.BLOCKED:
            QMessageBox.warning(self, "Acción bloqueada", plan.summary)
            return

        answer = QMessageBox.question(
            self,
            "Confirmar cambio en Inicio de Windows",
            f"{plan.summary}\n\n¿Deseas aplicar este cambio?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            execute_toggle_startup_app(plan, policy_engine=self.policy, approved=True)
            self.refresh_startup_apps()
            self.status_bar_label.setText(f"Actualizado: {plan.summary}")
        except Exception as exc:
            QMessageBox.critical(self, "Error al modificar inicio", str(exc))

    def run_cleanup(self, dry_run: bool = True) -> None:
        self.btn_clean.setEnabled(False)
        self.btn_dry_clean.setEnabled(False)
        mode_text = "escaneando temporales (dry-run)..." if dry_run else "limpiando temporales seguros..."
        self.status_bar_label.setText(f"Ejecutando: {mode_text}")

        worker = CleanupWorker(self.settings, self.policy, dry_run=dry_run)
        worker.finished_cleanup.connect(self._on_cleanup_done)
        worker.failed.connect(self._on_cleanup_error)
        self._track_worker(worker)
        worker.start()

    def _on_cleanup_done(self, result: CleanupResult) -> None:
        self.btn_clean.setEnabled(True)
        self.btn_dry_clean.setEnabled(True)
        mb = round(result.bytes_freed / (1024**2), 2)
        prefix = "Vista previa" if result.dry_run else "Limpieza completada"
        msg = f"{prefix}: {len(result.deleted_files)} archivo(s), {mb} MB (omitidos: {len(result.skipped_files)})."
        self.status_bar_label.setText(msg)
        self.chat_feed.add_message("PC Assistant", msg, is_user=False)
        self.cleanup_finished.emit(msg)
        if not result.dry_run:
            self.refresh_metrics()

    def _on_cleanup_error(self, err: str) -> None:
        self.btn_clean.setEnabled(True)
        self.btn_dry_clean.setEnabled(True)
        self.status_bar_label.setText(f"Error en limpieza: {err}")

    def ask_software_optimization(self) -> None:
        """Abre el chat y pide un análisis de optimización y alternativas ligeras."""
        self.open_tab(2)
        self.send_preset_message(
            "Analiza las aplicaciones que más consumen ahora en mi PC y sugiéreme cómo optimizarlas "
            "(juegos, Discord, Chrome u otras) y si existen alternativas más ligeras."
        )

    def send_preset_message(self, prompt: str) -> None:
        self.chat_input.setText(prompt)
        self.send_chat_message()

    def send_chat_message(self) -> None:
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        self.chat_feed.add_message("Tú", text, is_user=True)
        self.btn_send.setEnabled(False)
        self.status_bar_label.setText("Pensando...")

        worker = ChatWorker(text, self.chat_engine)
        worker.finished_reply.connect(self._on_chat_reply)
        worker.failed.connect(self._on_chat_error)
        self._track_worker(worker)
        worker.start()

    def _on_chat_reply(self, reply: ChatResponse) -> None:
        self.btn_send.setEnabled(True)
        self.status_bar_label.setText("Listo.")
        self.chat_feed.add_message("PC Assistant", reply.text, is_user=False)

        if reply.pending_plan is not None:
            answer = QMessageBox.question(
                self,
                "Confirmación requerida",
                f"{reply.pending_plan.summary}\n\n¿Deseas ejecutar esta acción ahora?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                outcome = execute_confirmed_plan(reply.pending_plan, self.policy)
                self.chat_feed.add_message("PC Assistant", outcome, is_user=False)
                if reply.pending_plan.action_type == "toggle_startup_app":
                    self.refresh_startup_apps()
            else:
                self.chat_feed.add_message("PC Assistant", "Acción cancelada por el usuario.", is_user=False)

    def _on_chat_error(self, err: str) -> None:
        self.btn_send.setEnabled(True)
        self.status_bar_label.setText("Error en el chat.")
        self.chat_feed.add_message("PC Assistant", f"Error: {err}", is_user=False)

    def prepare_for_quit(self) -> None:
        self._force_quit = True
        self.stop_monitoring()
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.minimize_to_tray and not self._force_quit:
            event.ignore()
            self.hide()
            return
        self.stop_monitoring()
        event.accept()
