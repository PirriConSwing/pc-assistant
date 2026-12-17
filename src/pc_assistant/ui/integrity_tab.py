"""Pestaña 'Integridad Windows': diagnóstico y reparación oficial (DISM, SFC, CHKDSK) con UAC."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.i18n import tr
from pc_assistant.integrity import (
    INTEGRITY_CHECKS,
    IntegrityRunResult,
    build_confirmation_prompt,
    execute_integrity_check,
    plan_integrity_check,
)
from pc_assistant.network.optimizer import is_user_admin
from pc_assistant.policy import ActionPlan, PolicyEngine
from pc_assistant.ui.storage_panel import StorageAnalyzerWidget
from pc_assistant.ui.widgets import LoadingBanner


class _IntegrityWorker(QThread):
    """Ejecuta un examen de integridad en segundo plano sin congelar la UI."""

    finished_result = Signal(object)
    failed = Signal(str)

    def __init__(self, plan: ActionPlan, policy: PolicyEngine) -> None:
        super().__init__()
        self._plan = plan
        self._policy = policy

    def run(self) -> None:
        try:
            res = execute_integrity_check(self._plan, policy_engine=self._policy, approved=True)
            self.finished_result.emit(res)
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class IntegrityTab(QWidget):
    """Pestaña de exámenes de integridad del sistema Windows con PowerShell Admin (UAC)."""

    status_message = Signal(str)
    ask_ai_requested = Signal(str)

    def __init__(self, policy: PolicyEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.policy = policy
        self._workers: list[object] = []
        self._check_buttons: dict[str, QPushButton] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        self.sub_tabs = QTabWidget()
        repair_page = QWidget()
        root = QVBoxLayout(repair_page)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        self.lbl_info = QLabel(tr("int_info"))
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color: #c7b8e8;")

        admin_txt = tr("int_admin_on") if is_user_admin() else tr("int_admin_uac")
        self.lbl_admin_state = QLabel(admin_txt)
        self.lbl_admin_state.setStyleSheet(
            "background-color: #1f1633; color: #ffd8b3; border: 1px solid #362559; "
            "border-radius: 10px; padding: 5px 10px; font-size: 12px; font-weight: 700;"
        )
        top_row.addWidget(self.lbl_info, 1)
        top_row.addWidget(self.lbl_admin_state)
        root.addLayout(top_row)

        grid = QGridLayout()
        grid.setSpacing(8)

        layout_specs = [
            ("dism_check", "int_dism_check", True, 0, 0),
            ("dism_scan", "int_dism_scan", True, 0, 1),
            ("chkdsk_readonly", "int_chkdsk", True, 0, 2),
            ("dism_restore", "int_dism_restore", False, 1, 0),
            ("sfc_scan", "int_sfc", False, 1, 1),
            ("full_dism_sfc", "int_full_repair", False, 1, 2),
        ]

        for key, i18n_key, is_secondary, row, col in layout_specs:
            spec = INTEGRITY_CHECKS[key]
            btn = QPushButton(tr(i18n_key))
            if is_secondary:
                btn.setObjectName("secondaryBtn")
            btn.setMinimumHeight(38)
            mode = "Repara archivos del sistema" if spec.modifies_system else "Solo lectura (no modifica archivos)"
            btn.setToolTip(
                f"{spec.description}\n• Modo: {mode}\n• Duración estimada: {spec.estimated_time}\n• Comando: {spec.command}"
            )
            btn.clicked.connect(lambda _checked=False, k=key: self.run_check(k))
            self._check_buttons[key] = btn
            grid.addWidget(btn, row, col)

        root.addLayout(grid)

        self.integrity_loader = LoadingBanner()
        root.addWidget(self.integrity_loader)

        self.lbl_result_summary = QLabel(tr("int_summary_idle"))
        self.lbl_result_summary.setWordWrap(True)
        self.lbl_result_summary.setStyleSheet(
            "background-color: #1f1633; color: #ffd8b3; border: 1px solid #362559; "
            "border-radius: 12px; padding: 8px 14px; font-weight: 600;"
        )
        root.addWidget(self.lbl_result_summary)

        self.output_console = QPlainTextEdit()
        self.output_console.setReadOnly(True)
        self.output_console.setPlaceholderText(tr("int_console_placeholder"))
        self.output_console.setFont(QFont("Consolas", 10))
        root.addWidget(self.output_console, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.btn_copy_log = QPushButton(tr("int_copy_log"))
        self.btn_copy_log.setObjectName("secondaryBtn")
        self.btn_copy_log.clicked.connect(self.copy_output_to_clipboard)

        self.btn_clear_log = QPushButton(tr("int_clear_log"))
        self.btn_clear_log.setObjectName("secondaryBtn")
        self.btn_clear_log.clicked.connect(self.clear_output)

        footer.addWidget(self.btn_copy_log)
        footer.addWidget(self.btn_clear_log)
        root.addLayout(footer)

        self.storage_panel = StorageAnalyzerWidget(policy=self.policy)
        self.storage_panel.status_message.connect(self.status_message.emit)
        self.storage_panel.ask_ai_requested.connect(self.ask_ai_requested.emit)
        self.sub_tabs.addTab(repair_page, tr("int_sub_repair"))
        self.sub_tabs.addTab(self.storage_panel, tr("int_sub_storage"))
        outer.addWidget(self.sub_tabs, 1)

    def apply_translations(self) -> None:
        """Actualiza los textos de los botones al idioma activo."""
        key_map = {
            "dism_check": "int_dism_check",
            "dism_scan": "int_dism_scan",
            "chkdsk_readonly": "int_chkdsk",
            "dism_restore": "int_dism_restore",
            "sfc_scan": "int_sfc",
            "full_dism_sfc": "int_full_repair",
        }
        for check_key, i18n_key in key_map.items():
            if check_key in self._check_buttons:
                self._check_buttons[check_key].setText(tr(i18n_key))
        self.btn_copy_log.setText(tr("int_copy_log"))
        self.btn_clear_log.setText(tr("int_clear_log"))
        self.lbl_info.setText(tr("int_info"))
        self.lbl_admin_state.setText(tr("int_admin_on") if is_user_admin() else tr("int_admin_uac"))
        self.output_console.setPlaceholderText(tr("int_console_placeholder"))
        self.sub_tabs.setTabText(0, tr("int_sub_repair"))
        self.sub_tabs.setTabText(1, tr("int_sub_storage"))
        self.storage_panel.apply_translations()
        if not self.output_console.toPlainText().strip():
            self.lbl_result_summary.setText(tr("int_summary_idle"))

    def _set_buttons_enabled(self, enabled: bool) -> None:
        for btn in self._check_buttons.values():
            btn.setEnabled(enabled)

    def _track_worker(self, worker: object) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)  # type: ignore[attr-defined]

    def shutdown_workers(self) -> None:
        """Detiene hilos activos al cerrar la aplicación."""
        self.storage_panel.shutdown_workers()
        for worker in list(self._workers):
            if hasattr(worker, "isRunning") and worker.isRunning():  # type: ignore[attr-defined]
                worker.requestInterruption()  # type: ignore[attr-defined]
                worker.wait(500)  # type: ignore[attr-defined]

    def run_check(self, check_key: str) -> None:
        """Solicita confirmación explícita y lanza el examen en segundo plano con UAC."""
        plan = plan_integrity_check(check_key)
        spec = INTEGRITY_CHECKS[check_key]
        is_warning, body = build_confirmation_prompt(check_key)
        if is_warning:
            ans = QMessageBox.warning(
                self,
                tr("msg_int_warn_title").format(title=spec.title),
                body,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
        else:
            ans = QMessageBox.question(
                self,
                tr("msg_int_confirm_title").format(title=spec.title),
                body,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
        if ans != QMessageBox.StandardButton.Yes:
            return

        self._set_buttons_enabled(False)
        self.integrity_loader.start(tr("int_loading_fmt").format(title=spec.title, time=spec.estimated_time))
        self.status_message.emit(f"Ejecutando {spec.title}...")
        self.lbl_result_summary.setText(f"Ejecutando {spec.title}... Por favor espera.")
        self.output_console.setPlainText(f"> {spec.command}\n\nEsperando resultado del proceso elevado...")

        worker = _IntegrityWorker(plan=plan, policy=self.policy)
        worker.finished_result.connect(self._on_check_finished)
        worker.failed.connect(self._on_check_failed)
        self._track_worker(worker)
        worker.start()

    def _on_check_finished(self, result: IntegrityRunResult) -> None:
        self.integrity_loader.stop()
        self._set_buttons_enabled(True)

        reboot_note = " · ⚠ Se recomienda reiniciar Windows." if result.needs_reboot else ""
        verdict = f"{result.title} ({result.duration_sec}s): {result.summary}{reboot_note}"
        self.lbl_result_summary.setText(verdict)
        self.status_message.emit(verdict)
        self.output_console.setPlainText(result.raw_output or result.summary)

    def _on_check_failed(self, err: str) -> None:
        self.integrity_loader.stop()
        self._set_buttons_enabled(True)
        msg = f"Error al ejecutar examen de integridad: {err}"
        self.lbl_result_summary.setText(msg)
        self.status_message.emit(msg)
        self.output_console.setPlainText(msg)

    def copy_output_to_clipboard(self) -> None:
        text = self.output_console.toPlainText().strip()
        if not text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.status_message.emit("Informe de integridad copiado al portapapeles.")

    def clear_output(self) -> None:
        self.output_console.clear()
        self.status_message.emit("Salida de integridad limpiada.")
