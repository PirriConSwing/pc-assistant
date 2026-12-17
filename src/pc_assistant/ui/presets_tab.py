"""Pestaña 'Presets': perfiles de optimización integrados, personalizados y asistente IA/local."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.ai.provider import AIProvider
from pc_assistant.config import Settings
from pc_assistant.i18n import tr
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel
from pc_assistant.presets import (
    BUILTIN_PRESETS,
    DEFAULT_PRESETS_PATH,
    OptimizationPreset,
    PresetExecutionReport,
    capture_current_state_as_preset,
    delete_custom_preset,
    duplicate_preset,
    execute_apply_preset,
    generate_preset_with_ai,
    load_custom_presets,
    localize_preset,
    plan_apply_preset,
    rename_custom_preset,
    upsert_custom_preset,
)
from pc_assistant.services_optimizer import (
    CURATED_SERVICES,
    SYSTEM_TWEAKS,
    execute_restore_services_backup,
    localize_service,
    localize_tweak,
    plan_restore_services_backup,
)
from pc_assistant.ui.widgets import LoadingBanner


class _PresetGenerateWorker(QThread):
    finished_preset = Signal(object, bool)

    def __init__(
        self,
        answers: dict[str, object],
        settings: Settings,
        policy: PolicyEngine,
        provider: AIProvider | None,
    ) -> None:
        super().__init__()
        self._answers = answers
        self._settings = settings
        self._policy = policy
        self._provider = provider

    def run(self) -> None:
        preset, used_ai = generate_preset_with_ai(
            answers=self._answers,
            settings=self._settings,
            policy=self._policy,
            provider=self._provider,
        )
        self.finished_preset.emit(preset, used_ai)


class _PresetApplyWorker(QThread):
    finished_report = Signal(object)

    def __init__(self, plan: ActionPlan, policy: PolicyEngine) -> None:
        super().__init__()
        self._plan = plan
        self._policy = policy

    def run(self) -> None:
        report = execute_apply_preset(self._plan, self._policy, approved=True)
        self.finished_report.emit(report)


class _RestoreBackupWorker(QThread):
    finished_ok = Signal(bool)

    def __init__(self, plan: ActionPlan, policy: PolicyEngine) -> None:
        super().__init__()
        self._plan = plan
        self._policy = policy

    def run(self) -> None:
        ok = execute_restore_services_backup(self._plan, self._policy, approved=True)
        self.finished_ok.emit(ok)


class _CaptureCurrentWorker(QThread):
    finished_preset = Signal(object)

    def run(self) -> None:
        preset = capture_current_state_as_preset()
        self.finished_preset.emit(preset)


class PresetWizardDialog(QDialog):
    """Diálogo en 2 pasos: cuestionario IA/local y editor de servicios/ajustes/energía."""

    def __init__(
        self,
        settings: Settings,
        policy: PolicyEngine,
        provider: AIProvider | None = None,
        preset: OptimizationPreset | None = None,
        wizard: bool = True,
        source_note: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._policy = policy
        self._provider = provider
        self._editing_id = preset.id if (preset and not preset.builtin) else ""
        self._result_preset: OptimizationPreset | None = None
        self._gen_worker: _PresetGenerateWorker | None = None
        self._wizard_mode = wizard and preset is None

        self.setWindowTitle(tr("preset_wiz_title") if self._wizard_mode else tr("preset_wiz_edit_title"))
        self.setMinimumSize(680, 580)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_step1_page())
        self.stack.addWidget(self._build_step2_page())
        root.addWidget(self.stack, 1)

        if preset is not None:
            self._load_preset_into_editor(preset, source_note=source_note)
            self.stack.setCurrentIndex(1)
        elif not self._wizard_mode:
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)

    @property
    def result_preset(self) -> OptimizationPreset | None:
        return self._result_preset

    def _build_step1_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        lbl_step = QLabel(tr("preset_wiz_step1"))
        lbl_step.setObjectName("assistantSender")
        layout.addWidget(lbl_step)

        form = QFormLayout()
        form.setSpacing(10)

        self.usage_combo = QComboBox()
        for key, tr_key in (
            ("gaming", "preset_opt_gaming"),
            ("work", "preset_opt_work"),
            ("creative", "preset_opt_creative"),
            ("mixed", "preset_opt_mixed"),
        ):
            self.usage_combo.addItem(tr(tr_key), userData=key)
        form.addRow(QLabel(tr("preset_q_usage")), self.usage_combo)

        self.form_combo = QComboBox()
        self.form_combo.addItem(tr("preset_opt_desktop"), userData="desktop")
        self.form_combo.addItem(tr("preset_opt_laptop"), userData="laptop")
        form.addRow(QLabel(tr("preset_q_form")), self.form_combo)

        self.chk_q_xbox = QCheckBox(tr("preset_q_xbox"))
        self.chk_q_xbox.setChecked(True)
        form.addRow("", self.chk_q_xbox)

        self.chk_q_search = QCheckBox(tr("preset_q_search"))
        self.chk_q_search.setChecked(True)
        form.addRow("", self.chk_q_search)

        self.chk_q_visuals = QCheckBox(tr("preset_q_visuals"))
        self.chk_q_visuals.setChecked(True)
        form.addRow("", self.chk_q_visuals)

        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText(tr("preset_notes_ph"))
        form.addRow(QLabel(tr("preset_q_notes")), self.notes_input)

        layout.addLayout(form)

        self.gen_banner = LoadingBanner()
        layout.addWidget(self.gen_banner)
        layout.addStretch(1)

        btns = QHBoxLayout()
        btn_cancel = QPushButton(tr("btn_cancel"))
        btn_cancel.setObjectName("secondaryBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)

        self.btn_skip_manual = QPushButton(tr("preset_btn_skip_manual"))
        self.btn_skip_manual.setObjectName("secondaryBtn")
        self.btn_skip_manual.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_skip_manual.clicked.connect(lambda: self.stack.setCurrentIndex(1))

        self.btn_generate = QPushButton(tr("preset_btn_generate"))
        self.btn_generate.setObjectName("primaryBtn")
        self.btn_generate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_generate.clicked.connect(self._on_generate_clicked)

        btns.addWidget(btn_cancel)
        btns.addStretch(1)
        btns.addWidget(self.btn_skip_manual)
        btns.addWidget(self.btn_generate)
        layout.addLayout(btns)
        return page

    def _build_step2_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        lbl_step = QLabel(tr("preset_wiz_step2"))
        lbl_step.setObjectName("assistantSender")
        layout.addWidget(lbl_step)

        self.lbl_rationale = QLabel("")
        self.lbl_rationale.setWordWrap(True)
        layout.addWidget(self.lbl_rationale)

        meta = QFormLayout()
        meta.setSpacing(6)
        self.name_input = QLineEdit()
        self.desc_input = QLineEdit()
        meta.addRow(QLabel(tr("preset_lbl_name")), self.name_input)
        meta.addRow(QLabel(tr("preset_lbl_desc")), self.desc_input)

        self.power_combo = QComboBox()
        for key, tr_key in (
            ("keep", "preset_pwr_keep"),
            ("balanced", "preset_pwr_balanced"),
            ("high_performance", "preset_pwr_high"),
            ("power_saver", "preset_pwr_saver"),
        ):
            self.power_combo.addItem(tr(tr_key), userData=key)
        meta.addRow(QLabel(tr("preset_lbl_power")), self.power_combo)
        layout.addLayout(meta)

        extras_row = QHBoxLayout()
        self.chk_nic = QCheckBox(tr("preset_chk_nic"))
        self.chk_temp = QCheckBox(tr("preset_chk_temp"))
        extras_row.addWidget(self.chk_nic)
        extras_row.addWidget(self.chk_temp)
        layout.addLayout(extras_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_body = QWidget()
        sb_layout = QVBoxLayout(scroll_body)
        sb_layout.setSpacing(8)

        lbl_srvs = QLabel(tr("preset_lbl_services"))
        lbl_srvs.setObjectName("assistantSender")
        sb_layout.addWidget(lbl_srvs)

        srv_grid = QGridLayout()
        self._service_checks: dict[str, QCheckBox] = {}
        for idx, spec in enumerate(CURATED_SERVICES):
            label, desc, _imp = localize_service(spec)
            chk = QCheckBox(label)
            chk.setToolTip(desc)
            self._service_checks[spec.name] = chk
            srv_grid.addWidget(chk, idx // 2, idx % 2)
        sb_layout.addLayout(srv_grid)

        lbl_twks = QLabel(tr("preset_lbl_tweaks"))
        lbl_twks.setObjectName("assistantSender")
        sb_layout.addWidget(lbl_twks)

        self._tweak_checks: dict[str, QCheckBox] = {}
        for spec in SYSTEM_TWEAKS:
            label, desc, _sc = localize_tweak(spec)
            chk = QCheckBox(label)
            chk.setToolTip(desc)
            self._tweak_checks[spec.key] = chk
            sb_layout.addWidget(chk)

        sb_layout.addStretch(1)
        scroll.setWidget(scroll_body)
        layout.addWidget(scroll, 1)

        btns = QHBoxLayout()
        self.btn_back = QPushButton(tr("preset_btn_back"))
        self.btn_back.setObjectName("secondaryBtn")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setVisible(self._wizard_mode)
        self.btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))

        btn_cancel = QPushButton(tr("btn_cancel"))
        btn_cancel.setObjectName("secondaryBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)

        btn_save = QPushButton(tr("ai_btn_save"))
        btn_save.setObjectName("primaryBtn")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self._on_save)

        btns.addWidget(self.btn_back)
        btns.addStretch(1)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        layout.addLayout(btns)
        return page

    def _on_generate_clicked(self) -> None:
        if self._gen_worker is not None and self._gen_worker.isRunning():
            return
        answers: dict[str, object] = {
            "usage": str(self.usage_combo.currentData() or "mixed"),
            "form_factor": str(self.form_combo.currentData() or "desktop"),
            "uses_xbox": self.chk_q_xbox.isChecked(),
            "uses_search": self.chk_q_search.isChecked(),
            "keep_visuals": self.chk_q_visuals.isChecked(),
            "notes": self.notes_input.text().strip(),
        }
        self.btn_generate.setEnabled(False)
        self.gen_banner.start(tr("preset_generating"))
        worker = _PresetGenerateWorker(answers, self._settings, self._policy, self._provider)
        worker.finished_preset.connect(self._on_generated)
        self._gen_worker = worker
        worker.start()

    def _on_generated(self, preset: OptimizationPreset, used_ai: bool) -> None:
        self.gen_banner.stop()
        self.btn_generate.setEnabled(True)
        note = tr("preset_gen_ai_ok") if used_ai else tr("preset_gen_local_ok")
        self._load_preset_into_editor(preset, source_note=note)
        self.stack.setCurrentIndex(1)

    def _load_preset_into_editor(self, preset: OptimizationPreset, source_note: str) -> None:
        name, desc, rat = localize_preset(preset)
        self.name_input.setText(name)
        self.desc_input.setText(desc)
        info_lines = [line for line in (source_note, rat) if line]
        self.lbl_rationale.setText("\n".join(info_lines))
        self.lbl_rationale.setVisible(bool(info_lines))

        idx = self.power_combo.findData(preset.power_preference)
        if idx >= 0:
            self.power_combo.setCurrentIndex(idx)
        self.chk_nic.setChecked(preset.gaming_nic)
        self.chk_temp.setChecked(preset.clean_temp)

        disabled_set = {s.lower() for s in preset.disable_services}
        for srv_name, chk in self._service_checks.items():
            chk.setChecked(srv_name.lower() in disabled_set)

        tweaks_set = set(preset.apply_tweaks)
        for tk_key, chk in self._tweak_checks.items():
            chk.setChecked(tk_key in tweaks_set)

    def _on_save(self) -> None:
        services = [name for name, chk in self._service_checks.items() if chk.isChecked()]
        tweaks = [key for key, chk in self._tweak_checks.items() if chk.isChecked()]
        self._result_preset = OptimizationPreset(
            id=self._editing_id or "",
            name=self.name_input.text().strip() or "Preset personalizado",
            description=self.desc_input.text().strip(),
            builtin=False,
            disable_services=services,
            apply_tweaks=tweaks,
            power_preference=str(self.power_combo.currentData() or "keep"),
            gaming_nic=self.chk_nic.isChecked(),
            clean_temp=self.chk_temp.isChecked(),
            rationale=self.lbl_rationale.text().strip(),
        )
        self.accept()


class PresetsTab(QWidget):
    """Pestaña de Presets de optimización con perfiles integrados y personalizados."""

    status_message = Signal(str)

    def __init__(
        self,
        policy: PolicyEngine,
        settings: Settings,
        provider_getter: Callable[[], AIProvider | None] | None = None,
        presets_path: Path = DEFAULT_PRESETS_PATH,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.policy = policy
        self.settings = settings
        self._provider_getter = provider_getter
        self._presets_path = presets_path
        self._worker: QThread | None = None
        self._build_ui()
        self.reload_presets()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.lbl_header = QLabel(tr("preset_header"))
        self.lbl_header.setWordWrap(True)

        self.btn_capture_current = QPushButton(tr("preset_btn_capture"))
        self.btn_capture_current.setObjectName("secondaryBtn")
        self.btn_capture_current.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_capture_current.clicked.connect(self.capture_current_as_preset)

        self.btn_new_ai = QPushButton(tr("preset_btn_new_ai"))
        self.btn_new_ai.setObjectName("primaryBtn")
        self.btn_new_ai.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new_ai.clicked.connect(self.open_ai_wizard)

        self.btn_restore = QPushButton(tr("preset_btn_restore"))
        self.btn_restore.setObjectName("secondaryBtn")
        self.btn_restore.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_restore.clicked.connect(self.restore_backup_now)

        top.addWidget(self.lbl_header, 1)
        top.addWidget(self.btn_capture_current)
        top.addWidget(self.btn_new_ai)
        top.addWidget(self.btn_restore)
        root.addLayout(top)

        self.loading_banner = LoadingBanner()
        root.addWidget(self.loading_banner)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._cards_host = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(4, 4, 4, 4)
        self._cards_layout.setSpacing(10)
        scroll.setWidget(self._cards_host)
        root.addWidget(scroll, 1)

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                child_layout = item.layout()
                while child_layout.count():
                    c_item = child_layout.takeAt(0)
                    if c_item.widget() is not None:
                        c_item.widget().deleteLater()

    def _power_label(self, pref: str) -> str:
        mapping = {
            "keep": "preset_pwr_keep",
            "balanced": "preset_pwr_balanced",
            "high_performance": "preset_pwr_high",
            "power_saver": "preset_pwr_saver",
        }
        return tr(mapping.get(pref, "preset_pwr_keep"))

    def _make_preset_card(self, preset: OptimizationPreset) -> QFrame:
        card = QFrame()
        card.setObjectName("presetCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        name, desc, rat = localize_preset(preset)
        head = QHBoxLayout()
        head.setSpacing(8)
        lbl_name = QLabel(name)
        lbl_name.setObjectName("presetTitle")
        lbl_name.setWordWrap(True)
        badge = QLabel(tr("preset_badge_builtin") if preset.builtin else tr("preset_badge_custom"))
        badge.setObjectName("presetBadgeBuiltin" if preset.builtin else "presetBadgeCustom")
        head.addWidget(lbl_name, 1)
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)

        if desc:
            lbl_desc = QLabel(desc)
            lbl_desc.setObjectName("presetDesc")
            lbl_desc.setWordWrap(True)
            lbl_desc.setToolTip(rat)
            layout.addWidget(lbl_desc)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(6)
        pill_texts = [
            tr("preset_pill_services").format(n=len(preset.disable_services)),
            tr("preset_pill_tweaks").format(n=len(preset.apply_tweaks)),
            tr("preset_pill_power").format(pwr=self._power_label(preset.power_preference)),
        ]
        if preset.gaming_nic:
            pill_texts.append(tr("preset_pill_nic"))
        if preset.clean_temp:
            pill_texts.append(tr("preset_pill_temp"))
        for pt in pill_texts:
            pill = QLabel(pt)
            pill.setObjectName("presetMetaPill")
            pill.setToolTip(rat)
            pills_row.addWidget(pill)
        pills_row.addStretch(1)
        layout.addLayout(pills_row)

        layout.addStretch(1)

        divider = QFrame()
        divider.setObjectName("presetDivider")
        layout.addWidget(divider)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        btn_apply = QPushButton(tr("preset_btn_apply"))
        btn_apply.setObjectName("primaryBtn")
        btn_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_apply.clicked.connect(lambda _c=False, p=preset: self.apply_preset_now(p))
        actions.addWidget(btn_apply)

        if preset.builtin:
            btn_dup = QPushButton(tr("preset_btn_dup"))
            btn_dup.setObjectName("secondaryBtn")
            btn_dup.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_dup.clicked.connect(lambda _c=False, p=preset: self.duplicate_preset_now(p))
            actions.addWidget(btn_dup)
        else:
            btn_edit = QPushButton(tr("preset_btn_edit"))
            btn_edit.setObjectName("secondaryBtn")
            btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_edit.clicked.connect(lambda _c=False, p=preset: self.edit_preset_now(p))

            btn_ren = QPushButton(tr("preset_btn_rename"))
            btn_ren.setObjectName("secondaryBtn")
            btn_ren.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_ren.clicked.connect(lambda _c=False, p=preset: self.rename_preset_now(p))

            btn_del = QPushButton(tr("preset_btn_delete"))
            btn_del.setObjectName("disableBtn")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.clicked.connect(lambda _c=False, p=preset: self.delete_preset_now(p))

            actions.addWidget(btn_edit)
            actions.addWidget(btn_ren)
            actions.addWidget(btn_del)

        actions.addStretch(1)
        layout.addLayout(actions)
        return card

    def _add_cards_grid(self, presets: list[OptimizationPreset] | tuple[OptimizationPreset, ...]) -> None:
        grid = QGridLayout()
        grid.setSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for idx, p in enumerate(presets):
            grid.addWidget(self._make_preset_card(p), idx // 2, idx % 2)
        self._cards_layout.addLayout(grid)

    def reload_presets(self) -> None:
        """Recarga las tarjetas de presets integrados y personalizados en cuadrícula de 2 columnas."""
        self._clear_layout(self._cards_layout)

        lbl_builtin = QLabel(tr("preset_sec_builtin"))
        lbl_builtin.setObjectName("presetSectionTitle")
        self._cards_layout.addWidget(lbl_builtin)
        self._add_cards_grid(BUILTIN_PRESETS)

        lbl_custom = QLabel(tr("preset_sec_custom"))
        lbl_custom.setObjectName("presetSectionTitle")
        self._cards_layout.addWidget(lbl_custom)

        custom_items = load_custom_presets(presets_path=self._presets_path)
        if not custom_items:
            lbl_empty = QLabel(tr("preset_empty_custom"))
            lbl_empty.setObjectName("presetDesc")
            lbl_empty.setWordWrap(True)
            self._cards_layout.addWidget(lbl_empty)
        else:
            self._add_cards_grid(custom_items)

        self._cards_layout.addStretch(1)

    def capture_current_as_preset(self) -> None:
        """Lee la configuración activa del PC y abre el editor listo para nombrar y guardar."""
        if self._worker is not None and self._worker.isRunning():
            return
        self.btn_capture_current.setEnabled(False)
        self.loading_banner.start(tr("preset_capturing"))
        worker = _CaptureCurrentWorker()
        worker.finished_preset.connect(self._on_captured_current)
        self._worker = worker
        worker.start()

    def _on_captured_current(self, preset: OptimizationPreset) -> None:
        self.loading_banner.stop()
        self.btn_capture_current.setEnabled(True)
        provider = self._provider_getter() if self._provider_getter else None
        dlg = PresetWizardDialog(
            settings=self.settings,
            policy=self.policy,
            provider=provider,
            preset=preset,
            wizard=False,
            source_note=tr("preset_captured_note"),
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_preset is not None:
            saved = upsert_custom_preset(dlg.result_preset, presets_path=self._presets_path)
            self.reload_presets()
            self.status_message.emit(tr("preset_saved_msg").format(name=saved.name))

    def open_ai_wizard(self) -> None:
        provider = self._provider_getter() if self._provider_getter else None
        dlg = PresetWizardDialog(
            settings=self.settings,
            policy=self.policy,
            provider=provider,
            preset=None,
            wizard=True,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_preset is not None:
            saved = upsert_custom_preset(dlg.result_preset, presets_path=self._presets_path)
            self.reload_presets()
            self.status_message.emit(tr("preset_saved_msg").format(name=saved.name))

    def edit_preset_now(self, preset: OptimizationPreset) -> None:
        provider = self._provider_getter() if self._provider_getter else None
        dlg = PresetWizardDialog(
            settings=self.settings,
            policy=self.policy,
            provider=provider,
            preset=preset,
            wizard=False,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_preset is not None:
            saved = upsert_custom_preset(dlg.result_preset, presets_path=self._presets_path)
            self.reload_presets()
            self.status_message.emit(tr("preset_saved_msg").format(name=saved.name))

    def duplicate_preset_now(self, preset: OptimizationPreset) -> None:
        name, _desc, _rat = localize_preset(preset)
        saved = duplicate_preset(preset, f"{name} (Custom)", presets_path=self._presets_path)
        self.reload_presets()
        self.status_message.emit(tr("preset_saved_msg").format(name=saved.name))

    def rename_preset_now(self, preset: OptimizationPreset) -> None:
        new_name, ok = QInputDialog.getText(
            self,
            tr("preset_rename_title"),
            tr("preset_rename_prompt"),
            text=preset.name,
        )
        if ok and new_name.strip():
            if rename_custom_preset(preset.id, new_name.strip(), presets_path=self._presets_path):
                self.reload_presets()
                self.status_message.emit(tr("preset_saved_msg").format(name=new_name.strip()))

    def delete_preset_now(self, preset: OptimizationPreset) -> None:
        ans = QMessageBox.question(
            self,
            tr("preset_delete_title"),
            tr("preset_delete_confirm").format(name=preset.name),
        )
        if ans == QMessageBox.StandardButton.Yes:
            if delete_custom_preset(preset.id, presets_path=self._presets_path):
                self.reload_presets()
                self.status_message.emit(tr("preset_deleted_msg").format(name=preset.name))

    def apply_preset_now(self, preset: OptimizationPreset) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        plan = plan_apply_preset(preset)
        preview = "\n".join(f"• {item}" for item in plan.affected_items[:15])
        ans = QMessageBox.question(
            self,
            tr("preset_confirm_title"),
            f"{plan.summary}\n\n{preview}",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        self.loading_banner.start(tr("preset_applying"))
        worker = _PresetApplyWorker(plan, self.policy)
        worker.finished_report.connect(lambda rep, p=preset: self._on_preset_applied(p, rep))
        self._worker = worker
        worker.start()

    def _on_preset_applied(self, preset: OptimizationPreset, report: PresetExecutionReport) -> None:
        self.loading_banner.stop()
        if report.ok:
            name, _d, _r = localize_preset(preset)
            msg = tr("preset_applied_ok").format(
                name=name,
                srvs=report.services_count,
                twks=report.tweaks_count,
                mb=report.temp_freed_mb,
            )
            self.status_message.emit(msg)
        else:
            QMessageBox.warning(self, tr("preset_confirm_title"), report.message)

    def restore_backup_now(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        plan = plan_restore_services_backup()
        if plan.risk_level == RiskLevel.READ_ONLY:
            QMessageBox.information(self, tr("preset_btn_restore"), plan.summary)
            return
        preview = "\n".join(f"• {item}" for item in plan.affected_items)
        ans = QMessageBox.question(
            self,
            tr("preset_btn_restore"),
            f"{plan.summary}\n\n{preview}",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.loading_banner.start(tr("preset_btn_restore"))
        worker = _RestoreBackupWorker(plan, self.policy)
        worker.finished_ok.connect(self._on_restore_done)
        self._worker = worker
        worker.start()

    def _on_restore_done(self, ok: bool) -> None:
        self.loading_banner.stop()
        if ok:
            self.status_message.emit(tr("preset_btn_restore") + " ✓")
        else:
            QMessageBox.warning(self, tr("preset_btn_restore"), "No se pudo restaurar el backup (UAC cancelado o error).")

    def apply_translations(self) -> None:
        """Actualiza textos de la pestaña al idioma activo."""
        self.lbl_header.setText(tr("preset_header"))
        self.btn_capture_current.setText(tr("preset_btn_capture"))
        self.btn_new_ai.setText(tr("preset_btn_new_ai"))
        self.btn_restore.setText(tr("preset_btn_restore"))
        self.reload_presets()
