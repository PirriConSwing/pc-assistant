"""Pestaña 'Servicios y Optimización': telemetría, servicios, privacidad, tareas y energía en un solo sitio."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.i18n import tr
from pc_assistant.network.optimizer import get_last_elevated_error
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.services_optimizer import (
    ServicesOverviewSnapshot,
    collect_services_overview,
    execute_restore_services_backup,
    execute_safe_optimization_profile,
    execute_set_power_plan,
    execute_toggle_service,
    execute_toggle_tweak,
    localize_service,
    localize_tweak,
    plan_restore_services_backup,
    plan_safe_optimization_profile,
    plan_set_power_plan,
    plan_toggle_service,
    plan_toggle_tweak,
)
from pc_assistant.ui.widgets import LoadingBanner, configure_table_columns


class _ServicesScanWorker(QThread):
    """Lee servicios, ajustes de sistema y planes de energía sin bloquear la UI."""

    finished_data = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.finished_data.emit(collect_services_overview())
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class ServicesOptimizationTab(QWidget):
    """Pestaña unificada para reducir telemetría, servicios innecesarios y consumo de Windows."""

    status_message = Signal(str)

    def __init__(self, policy: PolicyEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.policy = policy
        self._workers: list[object] = []
        self._last_overview: ServicesOverviewSnapshot | None = None
        self._build_ui()

    def _build_card(self, title: str, initial: str = "--", tooltip: str = "") -> tuple[QFrame, QLabel, QLabel]:
        card = QFrame()
        card.setStyleSheet(
            "QFrame { background-color: #1d1430; border: 1px solid #362559; "
            "border-radius: 16px; padding: 10px; }"
        )
        if tooltip:
            card.setToolTip(tooltip)
        layout = QVBoxLayout(card)
        layout.setSpacing(4)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("color: #b8a7dc; font-size: 12px; font-weight: 600; border: none;")
        lbl_v = QLabel(initial)
        lbl_v.setStyleSheet("color: #ffd8b3; font-size: 15px; font-weight: 800; border: none;")
        layout.addWidget(lbl_t)
        layout.addWidget(lbl_v)
        return card, lbl_t, lbl_v

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Tarjetas de resumen superior
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        c_srv, self.lbl_services_card_title, self.lbl_services_card = self._build_card(
            tr("srv_card_services"),
            "--",
            "Cantidad de servicios innecesarios activos frente al total analizado.",
        )
        c_twk, self.lbl_tweaks_card_title, self.lbl_tweaks_card = self._build_card(
            tr("srv_card_tweaks"),
            "--",
            "Ajustes de telemetría, publicidad, apps en segundo plano y tareas ya optimizados.",
        )
        c_pwr, self.lbl_power_card_title, self.lbl_power_card = self._build_card(
            tr("srv_card_power"),
            "--",
            "Plan de energía actual de Windows (Equilibrado, Alto rendimiento, etc.).",
        )
        cards_row.addWidget(c_srv)
        cards_row.addWidget(c_twk)
        cards_row.addWidget(c_pwr)
        root.addLayout(cards_row)

        # Barra de plan de energía + acciones rápidas
        power_bar = QHBoxLayout()
        power_bar.setSpacing(8)
        self.lbl_power_prefix = QLabel(tr("srv_power_lbl"))
        self.lbl_power_prefix.setStyleSheet("color: #c7b8e8; font-weight: 600;")
        self.power_combo = QComboBox()
        self.power_combo.setToolTip("Elige el plan de energía de Windows que prefieras.")
        self.btn_apply_power = QPushButton(tr("srv_power_apply"))
        self.btn_apply_power.setObjectName("secondaryBtn")
        self.btn_apply_power.setMinimumHeight(38)
        self.btn_apply_power.clicked.connect(self.apply_selected_power_plan)
        power_bar.addWidget(self.lbl_power_prefix)
        power_bar.addWidget(self.power_combo, 1)
        power_bar.addWidget(self.btn_apply_power)
        root.addLayout(power_bar)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_analyze = QPushButton(tr("srv_analyze"))
        self.btn_analyze.setMinimumHeight(38)
        self.btn_analyze.setToolTip("Lee el estado actual de servicios, registro, tareas y energía sin modificar nada.")
        self.btn_analyze.clicked.connect(self.refresh_overview)

        self.btn_apply_safe = QPushButton(tr("srv_apply_safe"))
        self.btn_apply_safe.setObjectName("primaryBtn")
        self.btn_apply_safe.setMinimumHeight(38)
        self.btn_apply_safe.setToolTip(
            "Desactiva en 1 clic solo telemetría y servicios de impacto cero (sin tocar Xbox ni Windows Search). "
            "Guarda backup reversible."
        )
        self.btn_apply_safe.clicked.connect(self.apply_safe_profile_now)

        self.btn_restore = QPushButton(tr("srv_restore"))
        self.btn_restore.setObjectName("secondaryBtn")
        self.btn_restore.setMinimumHeight(38)
        self.btn_restore.setToolTip("Restaura todos los servicios, ajustes y plan de energía desde data/services_backup.json.")
        self.btn_restore.clicked.connect(self.restore_backup_now)

        actions.addWidget(self.btn_analyze)
        actions.addWidget(self.btn_apply_safe)
        actions.addWidget(self.btn_restore)
        root.addLayout(actions)

        self.services_loader = LoadingBanner()
        root.addWidget(self.services_loader)

        self.subtabs = QTabWidget()
        self.subtabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.subtabs.addTab(self._build_services_subtab(), tr("srv_sub_services"))
        self.subtabs.addTab(self._build_tweaks_subtab(), tr("srv_sub_tweaks"))
        root.addWidget(self.subtabs, 1)

    def _build_services_subtab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.lbl_services_hint = QLabel(tr("srv_hint_services"))
        self.lbl_services_hint.setWordWrap(True)
        self.lbl_services_hint.setStyleSheet("color: #c7b8e8; font-size: 12px;")
        layout.addWidget(self.lbl_services_hint)

        self.services_table = QTableWidget(0, 5)
        self.services_table.setMinimumHeight(150)
        self.services_table.setHorizontalHeaderLabels(
            [tr("col_service"), tr("col_desc"), tr("col_impact"), tr("col_status"), tr("col_action")]
        )
        configure_table_columns(self.services_table, stretch_col=1)
        layout.addWidget(self.services_table)
        return page

    def _build_tweaks_subtab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.lbl_tweaks_hint = QLabel(tr("srv_hint_tweaks"))
        self.lbl_tweaks_hint.setWordWrap(True)
        self.lbl_tweaks_hint.setStyleSheet("color: #c7b8e8; font-size: 12px;")
        layout.addWidget(self.lbl_tweaks_hint)

        self.tweaks_table = QTableWidget(0, 5)
        self.tweaks_table.setMinimumHeight(150)
        self.tweaks_table.setHorizontalHeaderLabels(
            [tr("col_tweak"), tr("col_desc"), tr("col_scope"), tr("col_status"), tr("col_action")]
        )
        configure_table_columns(self.tweaks_table, stretch_col=1)
        layout.addWidget(self.tweaks_table)
        return page

    def apply_translations(self) -> None:
        self.lbl_services_card_title.setText(tr("srv_card_services"))
        self.lbl_tweaks_card_title.setText(tr("srv_card_tweaks"))
        self.lbl_power_card_title.setText(tr("srv_card_power"))
        self.lbl_power_prefix.setText(tr("srv_power_lbl"))
        self.btn_analyze.setText(tr("srv_analyze"))
        self.btn_apply_safe.setText(tr("srv_apply_safe"))
        self.btn_restore.setText(tr("srv_restore"))
        self.btn_apply_power.setText(tr("srv_power_apply"))
        self.subtabs.setTabText(0, tr("srv_sub_services"))
        self.subtabs.setTabText(1, tr("srv_sub_tweaks"))
        self.lbl_services_hint.setText(tr("srv_hint_services"))
        self.lbl_tweaks_hint.setText(tr("srv_hint_tweaks"))
        self.services_table.setHorizontalHeaderLabels(
            [tr("col_service"), tr("col_desc"), tr("col_impact"), tr("col_status"), tr("col_action")]
        )
        self.tweaks_table.setHorizontalHeaderLabels(
            [tr("col_tweak"), tr("col_desc"), tr("col_scope"), tr("col_status"), tr("col_action")]
        )
        if self._last_overview is not None:
            self.render_overview(self._last_overview)

    def _track_worker(self, worker: object) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)  # type: ignore[attr-defined]

    def shutdown_workers(self) -> None:
        for worker in list(self._workers):
            if hasattr(worker, "isRunning") and worker.isRunning():  # type: ignore[attr-defined]
                worker.requestInterruption()  # type: ignore[attr-defined]
                worker.wait(500)  # type: ignore[attr-defined]

    def refresh_overview(self) -> None:
        self.btn_analyze.setEnabled(False)
        self.services_loader.start(tr("srv_scanning"))
        self.status_message.emit(tr("srv_status_scanning"))
        worker = _ServicesScanWorker()
        worker.finished_data.connect(self.render_overview)
        worker.failed.connect(self._on_scan_error)
        self._track_worker(worker)
        worker.start()

    def _on_scan_error(self, err: str) -> None:
        self.services_loader.stop()
        self.btn_analyze.setEnabled(True)
        self.status_message.emit(f"Error analizando servicios: {err}")

    def render_overview(self, overview: ServicesOverviewSnapshot) -> None:
        self.services_loader.stop()
        self.btn_analyze.setEnabled(True)
        self._last_overview = overview

        installed = [s for s in overview.services if s.installed]
        active_or_enabled = [s for s in installed if s.running or s.start_type.lower() != "disabled"]
        self.lbl_services_card.setText(
            tr("srv_fmt_active_of").format(active=len(active_or_enabled), total=len(installed))
        )

        applied_tw = sum(1 for t in overview.tweaks if t.applied)
        self.lbl_tweaks_card.setText(
            tr("srv_fmt_opt_of").format(opt=applied_tw, total=len(overview.tweaks))
        )

        active_plan = next((p for p in overview.power_plans if p.active), None)
        self.lbl_power_card.setText(active_plan.name if active_plan else tr("srv_power_not_found"))

        self.power_combo.blockSignals(True)
        self.power_combo.clear()
        for p in overview.power_plans:
            suffix = tr("srv_active_suffix") if p.active else ""
            self.power_combo.addItem(f"{p.name}{suffix}", userData=(p.guid, p.name))
        if active_plan:
            for idx in range(self.power_combo.count()):
                data = self.power_combo.itemData(idx)
                if data and data[0] == active_plan.guid:
                    self.power_combo.setCurrentIndex(idx)
                    break
        self.power_combo.blockSignals(False)

        self._render_services_table(overview)
        self._render_tweaks_table(overview)
        self.status_message.emit(tr("srv_status_done"))

    def _render_services_table(self, overview: ServicesOverviewSnapshot) -> None:
        self.services_table.setRowCount(len(overview.services))
        for row, st in enumerate(overview.services):
            self.services_table.setRowHeight(row, 42)
            label, desc, impact = localize_service(st.spec)
            self.services_table.setItem(row, 0, QTableWidgetItem(label))
            self.services_table.setItem(row, 1, QTableWidgetItem(desc))
            self.services_table.setItem(row, 2, QTableWidgetItem(impact))

            if not st.installed:
                self.services_table.setItem(row, 3, QTableWidgetItem(tr("srv_state_missing")))
                lbl = QLabel("—")
                self.services_table.setCellWidget(row, 4, lbl)
                continue

            is_disabled = st.start_type.lower() == "disabled" and not st.running
            state_txt = (
                tr("srv_state_disabled")
                if is_disabled
                else f"● {tr('srv_state_running') if st.running else st.start_type}"
            )
            self.services_table.setItem(row, 3, QTableWidgetItem(state_txt))

            target_disable = not is_disabled
            btn = QPushButton(tr("btn_disable") if target_disable else tr("btn_enable"))
            btn.setObjectName("disableBtn" if target_disable else "enableBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _checked=False, name=st.spec.name, dis=target_disable, opt=(not st.spec.safe_profile): self.toggle_service_now(
                    name, dis, is_optional=opt
                )
            )
            self.services_table.setCellWidget(row, 4, btn)

    def _render_tweaks_table(self, overview: ServicesOverviewSnapshot) -> None:
        self.tweaks_table.setRowCount(len(overview.tweaks))
        for row, tw in enumerate(overview.tweaks):
            self.tweaks_table.setRowHeight(row, 42)
            label, desc, scope = localize_tweak(tw.spec)
            self.tweaks_table.setItem(row, 0, QTableWidgetItem(label))
            self.tweaks_table.setItem(row, 1, QTableWidgetItem(desc))
            self.tweaks_table.setItem(row, 2, QTableWidgetItem(scope))
            state_txt = tr("srv_state_optimized") if tw.applied else tr("srv_state_default")
            self.tweaks_table.setItem(row, 3, QTableWidgetItem(state_txt))

            target_apply = not tw.applied
            btn = QPushButton(tr("btn_optimize_row") if target_apply else tr("btn_revert_row"))
            btn.setObjectName("enableBtn" if target_apply else "secondaryBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _checked=False, k=tw.spec.key, app=target_apply: self.toggle_tweak_now(k, app)
            )
            self.tweaks_table.setCellWidget(row, 4, btn)

    def toggle_service_now(self, service_name: str, disable: bool, is_optional: bool = False) -> None:
        plan = plan_toggle_service(service_name, disable=disable)
        if plan.risk_level == RiskLevel.BLOCKED:
            QMessageBox.warning(self, tr("msg_srv_protected_title"), plan.summary)
            return

        extra = tr("msg_srv_opt_warn") if is_optional and disable else ""
        ans = QMessageBox.question(
            self,
            tr("msg_srv_confirm_title"),
            tr("msg_srv_confirm_body").format(summary=plan.summary, extra=extra),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        ok = execute_toggle_service(plan, self.policy, approved=True)
        if ok:
            self.status_message.emit(f"Servicio '{service_name}' actualizado (backup guardado).")
            self.refresh_overview()
        else:
            err = get_last_elevated_error()
            QMessageBox.warning(self, tr("msg_srv_title"), err or tr("msg_uac_cancelled"))

    def toggle_tweak_now(self, tweak_key: str, apply_opt: bool) -> None:
        plan = plan_toggle_tweak(tweak_key, apply_optimization=apply_opt)
        ans = QMessageBox.question(
            self,
            tr("msg_tweak_confirm_title"),
            tr("msg_tweak_confirm_body").format(summary=plan.summary, item=plan.affected_items[0]),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        ok = execute_toggle_tweak(plan, self.policy, approved=True)
        if ok:
            self.status_message.emit("Ajuste aplicado correctamente (backup guardado).")
            self.refresh_overview()
        else:
            err = get_last_elevated_error()
            QMessageBox.warning(self, tr("msg_tweak_title"), err or tr("msg_uac_cancelled"))

    def apply_safe_profile_now(self) -> None:
        plan = plan_safe_optimization_profile(self._last_overview)
        if plan.risk_level == RiskLevel.READ_ONLY:
            QMessageBox.information(self, tr("msg_safe_profile_title"), plan.summary)
            return

        preview = "\n• ".join(plan.affected_items[:12])
        ans = QMessageBox.question(
            self,
            tr("msg_safe_profile_confirm_title"),
            tr("msg_safe_profile_confirm_body").format(summary=plan.summary, items=preview),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        ok = execute_safe_optimization_profile(plan, self.policy, approved=True)
        if ok:
            QMessageBox.information(self, tr("msg_safe_profile_title"), tr("msg_safe_profile_ok"))
            self.refresh_overview()
        else:
            err = get_last_elevated_error()
            QMessageBox.warning(self, tr("msg_safe_profile_title"), err or tr("msg_uac_cancelled"))

    def apply_selected_power_plan(self) -> None:
        data = self.power_combo.currentData()
        if not data:
            return
        guid, name = data
        prev_guid = ""
        if self._last_overview:
            active = next((p for p in self._last_overview.power_plans if p.active), None)
            if active:
                prev_guid = active.guid
        plan = plan_set_power_plan(guid, name, previous_guid=prev_guid)
        ans = QMessageBox.question(
            self,
            tr("msg_power_confirm_title"),
            tr("msg_power_confirm_body").format(summary=plan.summary),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if execute_set_power_plan(plan, self.policy, approved=True):
            self.status_message.emit(f"Plan de energía activado: {name}.")
            self.refresh_overview()
        else:
            QMessageBox.warning(self, tr("msg_power_title"), tr("msg_power_err"))

    def restore_backup_now(self) -> None:
        plan = plan_restore_services_backup()
        if plan.risk_level == RiskLevel.READ_ONLY:
            QMessageBox.information(self, tr("msg_net_restore_title"), plan.summary)
            return
        ans = QMessageBox.question(
            self,
            tr("msg_restore_confirm_title"),
            tr("msg_restore_confirm_body").format(
                summary=plan.summary,
                items="\n• ".join(plan.affected_items),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        if execute_restore_services_backup(plan, self.policy, approved=True):
            QMessageBox.information(self, tr("msg_net_restore_title"), tr("msg_restore_ok"))
            self.refresh_overview()
        else:
            err = get_last_elevated_error()
            QMessageBox.warning(self, tr("msg_net_restore_title"), err or tr("msg_uac_cancelled"))
