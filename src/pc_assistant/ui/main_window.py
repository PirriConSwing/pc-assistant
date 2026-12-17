"""Ventana principal de escritorio: morado oscuro, naranja claro, radiales, inicio y chat."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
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
from pc_assistant.ai.provider import (
    PROVIDER_DEFAULT_BASE_URLS,
    PROVIDER_PRESETS,
    discover_available_models,
    get_provider_api_key,
    test_ai_connection,
)
from pc_assistant.chat_local import ChatResponse, execute_confirmed_plan
from pc_assistant.cleaner import CleanupResult
from pc_assistant.config import (
    Settings,
    get_settings,
    save_ai_settings,
    save_language_setting,
    save_theme_setting,
)
from pc_assistant.i18n import resolve_language, set_language, tr
from pc_assistant.monitor import SystemSnapshot
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.ui.env_check_dialog import EnvironmentCheckDialog
from pc_assistant.ui.integrity_tab import IntegrityTab
from pc_assistant.ui.network_tab import NetworkTab
from pc_assistant.ui.presets_tab import PresetsTab
from pc_assistant.ui.services_tab import ServicesOptimizationTab
from pc_assistant.ui.specs_dialog import SystemSpecsDialog
from pc_assistant.ui.themes import THEMES, build_stylesheet, get_theme
from pc_assistant.ui.update_dialog import UpdateDialog
from pc_assistant.updater import UpdateInfo, check_for_updates
from pc_assistant.ui.widgets import (
    BrandLogoWidget,
    ButtonHoverHintFilter,
    ChatFeed,
    LoadingBanner,
    RadialGauge,
    configure_table_columns,
    create_brand_icon,
)
from pc_assistant.ui.workers import ChatWorker, CleanupWorker, MetricsWorker

PURPLE_ORANGE_STYLESHEET = build_stylesheet(THEMES["purple_orange"])


class _AITestWorker(QThread):
    finished_result = Signal(bool, str)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings

    def run(self) -> None:
        ok, msg = test_ai_connection(self._settings)
        self.finished_result.emit(ok, msg)


class _UpdateCheckWorker(QThread):
    finished_info = Signal(object, bool)

    def __init__(self, manual: bool = False) -> None:
        super().__init__()
        self._manual = manual

    def run(self) -> None:
        self.finished_info.emit(check_for_updates(), self._manual)


class AIConfigDialog(QDialog):
    """Diálogo sencillo para elegir proveedor, plan, URL base, modelo y API Key sin editar .env."""

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("ai_dlg_title"))
        self.resize(520, 410)
        self._settings = settings
        self._test_worker: _AITestWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        intro = QLabel(tr("ai_dlg_intro"))
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #c7b8e8; font-size: 12.5px;")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(8)

        self.provider_combo = QComboBox()
        self.provider_combo.addItems(list(PROVIDER_PRESETS.keys()))
        self.provider_combo.setCurrentText(settings.ai_provider)
        self.provider_combo.currentTextChanged.connect(self._on_provider_changed)

        self.plan_combo = QComboBox()
        self.plan_combo.addItems(
            [
                tr("ai_plan_free"),
                tr("ai_plan_pro"),
                tr("ai_plan_local"),
            ]
        )
        if not get_provider_api_key(settings) and settings.ai_provider != "ollama":
            self.plan_combo.setCurrentIndex(2)
        self.plan_combo.currentIndexChanged.connect(self._on_plan_changed)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)

        self.base_url_input = QLineEdit(settings.ai_base_url)
        self.base_url_input.setPlaceholderText(tr("ai_base_url_ph"))

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText(tr("ai_key_ph"))

        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(6)
        self._btn_toggle_key = QPushButton(tr("btn_show"))
        self._btn_toggle_key.setObjectName("secondaryBtn")
        self._btn_toggle_key.setCheckable(True)
        self._btn_toggle_key.toggled.connect(self._toggle_key_visibility)
        key_layout.addWidget(self.key_input, 1)
        key_layout.addWidget(self._btn_toggle_key)

        form.addRow(tr("ai_lbl_provider"), self.provider_combo)
        form.addRow(tr("ai_lbl_plan"), self.plan_combo)
        form.addRow(tr("ai_lbl_model"), self.model_combo)
        form.addRow(tr("ai_lbl_base_url"), self.base_url_input)
        form.addRow(tr("ai_lbl_api_key"), key_row)
        layout.addLayout(form)

        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet("color: #ffd8b3; font-size: 12px; font-weight: 600;")
        layout.addWidget(self.lbl_error)

        hint = QLabel(tr("ai_free_keys_hint"))
        hint.setOpenExternalLinks(True)
        hint.setStyleSheet("color: #a998cc; font-size: 12px;")
        layout.addWidget(hint)

        btns = QHBoxLayout()
        self._btn_test = QPushButton(tr("ai_btn_test"))
        self._btn_test.setObjectName("secondaryBtn")
        self._btn_test.clicked.connect(self._test_connection)

        btn_cancel = QPushButton(tr("btn_cancel"))
        btn_cancel.setObjectName("secondaryBtn")
        btn_cancel.clicked.connect(self.reject)

        btn_save = QPushButton(tr("ai_btn_save"))
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self._save_and_accept)

        btns.addWidget(self._btn_test)
        btns.addStretch(1)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        layout.addLayout(btns)

        self._on_provider_changed(settings.ai_provider)
        self.model_combo.setCurrentText(settings.ai_model)
        if settings.ai_base_url:
            self.base_url_input.setText(settings.ai_base_url)

    def _on_provider_changed(self, provider: str) -> None:
        self.model_combo.clear()
        self.model_combo.addItems(PROVIDER_PRESETS.get(provider, []))
        self.base_url_input.setText(PROVIDER_DEFAULT_BASE_URLS.get(provider, ""))
        self.base_url_input.setEnabled(provider not in {"gemini", "claude"})
        key_map = {
            "gemini": self._settings.gemini_api_key,
            "openai": self._settings.openai_api_key,
            "claude": self._settings.anthropic_api_key,
            "groq": self._settings.groq_api_key,
            "openrouter": self._settings.openrouter_api_key,
            "deepseek": self._settings.deepseek_api_key,
            "custom": self._settings.custom_api_key,
            "ollama": "",
        }
        self.key_input.setText(key_map.get(provider, ""))
        if provider == "ollama":
            self.key_input.setEnabled(False)
        else:
            self.key_input.setEnabled(self.plan_combo.currentIndex() != 2)

    def _on_plan_changed(self, index: int) -> None:
        if index == 2:
            self.key_input.clear()
            self.key_input.setEnabled(False)
        else:
            self.key_input.setEnabled(self.provider_combo.currentText() != "ollama")

    def _toggle_key_visibility(self, checked: bool) -> None:
        self.key_input.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)
        self._btn_toggle_key.setText(tr("btn_hide") if checked else tr("btn_show"))

    def _build_candidate_settings(self) -> Settings:
        prov = self.provider_combo.currentText()
        key = "" if self.plan_combo.currentIndex() == 2 else self.key_input.text().strip()
        kwargs: dict[str, object] = {
            "ai_provider": prov,
            "ai_model": self.model_combo.currentText().strip() or "gemini-3.5-flash-lite",
            "ai_base_url": self.base_url_input.text().strip(),
        }
        key_attr = {
            "gemini": "gemini_api_key",
            "openai": "openai_api_key",
            "claude": "anthropic_api_key",
            "groq": "groq_api_key",
            "openrouter": "openrouter_api_key",
            "deepseek": "deepseek_api_key",
            "custom": "custom_api_key",
        }.get(prov)
        if key_attr:
            kwargs[key_attr] = key
        return Settings(**kwargs)  # type: ignore[arg-type]

    def _test_connection(self) -> None:
        self._btn_test.setEnabled(False)
        self._btn_test.setText(tr("ai_btn_testing"))
        self.lbl_error.setStyleSheet("color: #ffd8b3; font-size: 12px; font-weight: 600;")
        self.lbl_error.setText(tr("ai_testing_msg"))
        self._test_worker = _AITestWorker(self._build_candidate_settings())
        self._test_worker.finished_result.connect(self._on_test_done)
        self._test_worker.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self._btn_test.setEnabled(True)
        self._btn_test.setText(tr("ai_btn_test"))
        self.lbl_error.setStyleSheet(
            f"color: {'#a7f3d0' if ok else '#ffb3b3'}; font-size: 12px; font-weight: 600;"
        )
        self.lbl_error.setText(msg)

    def _save_and_accept(self) -> None:
        prov = self.provider_combo.currentText()
        api_key = "" if self.plan_combo.currentIndex() == 2 else self.key_input.text().strip()
        if self.plan_combo.currentIndex() != 2 and prov not in {"ollama", "custom"} and not api_key:
            self.lbl_error.setStyleSheet("color: #ffb3b3; font-size: 12px; font-weight: 600;")
            self.lbl_error.setText("Pega tu API Key, elige Ollama local o selecciona 'Solo modo local'.")
            return
        save_ai_settings(
            provider=prov,
            model=self.model_combo.currentText().strip() or "gemini-3.5-flash-lite",
            api_key=api_key,
            base_url=self.base_url_input.text().strip(),
        )
        self.accept()


class MainWindow(QMainWindow):
    """Ventana principal de pc-assistant con Panel, Inicio de Windows y Chat Rápido."""

    snapshot_updated = Signal(object)
    cleanup_finished = Signal(str)
    quit_requested = Signal()

    def __init__(
        self,
        settings: Settings,
        policy: PolicyEngine,
        minimize_to_tray: bool = True,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.policy = policy
        set_language(settings.app_language)
        self.chat_engine = HybridAssistantEngine(settings=settings, policy=policy)
        self.minimize_to_tray = minimize_to_tray
        self._force_quit = False
        self._workers: list[object] = []
        self._current_theme = settings.app_theme or "purple_orange"
        self._large_font = False
        self._chat_open = False
        self._drawer_anim: QPropertyAnimation | None = None
        self._last_startup_apps: list[StartupApp] = []
        self._latest_update_info: UpdateInfo | None = None

        self.setWindowTitle("PC Assistant — Optimizador y Asistente Personal")
        self.setMinimumSize(940, 680)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            init_w = max(self.minimumWidth(), min(1160, avail.width() - 40))
            init_h = max(self.minimumHeight(), min(780, avail.height() - 40))
            self.resize(init_w, init_h)
        else:
            self.resize(1160, 780)

        self._ai_pulse_state = False
        self._ai_pulse_timer = QTimer(self)
        self._ai_pulse_timer.setInterval(750)
        self._ai_pulse_timer.timeout.connect(self._toggle_ai_pulse)

        self._build_ui()
        self._hover_hint_filter = ButtonHoverHintFilter(self.status_bar_label, self)
        self._hover_hint_filter.install_on_subtree(self)
        self.apply_theme(self._current_theme)
        self.apply_translations()
        self._setup_shortcuts()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(5000)
        self._refresh_timer.timeout.connect(self.refresh_metrics)

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(16, 12, 16, 12)
        root_layout.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)
        self.brand_logo = BrandLogoWidget()
        self.ai_badge = QLabel()

        self.lang_combo = QComboBox()
        self.lang_combo.setObjectName("langCombo")
        self.lang_combo.setFixedWidth(56)
        self.lang_combo.addItem("ES", userData="es")
        self.lang_combo.addItem("EN", userData="en")
        self.lang_combo.addItem("CA", userData="ca")
        lang_idx = self.lang_combo.findData(resolve_language(self.settings.app_language))
        if lang_idx >= 0:
            self.lang_combo.setCurrentIndex(lang_idx)
        self.lang_combo.setToolTip("Idioma de la interfaz / Interface language")
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)

        self.theme_combo = QComboBox()
        for key, pal in THEMES.items():
            self.theme_combo.addItem(pal.label, userData=key)
        theme_idx = self.theme_combo.findData(self._current_theme)
        if theme_idx >= 0:
            self.theme_combo.setCurrentIndex(theme_idx)
        self.theme_combo.setToolTip("Elige una paleta de colores suave a la vista.")
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)

        self.btn_specs = QPushButton(tr("btn_specs"))
        self.btn_specs.setObjectName("secondaryBtn")
        self.btn_specs.setToolTip(
            "Muestra las especificaciones del sistema y todo lo que PC Assistant ha rastreado en este equipo."
        )
        self.btn_specs.clicked.connect(self.open_specs_dialog)

        self.btn_env_check = QPushButton(tr("btn_env_ok"))
        self.btn_env_check.setObjectName("secondaryBtn")
        self.btn_env_check.setToolTip(
            "Comprueba que todos los requisitos (hardware, red, IA y router) estén listos."
        )
        self.btn_env_check.clicked.connect(self.open_env_check_dialog)

        self.btn_header_ai_plan = QPushButton("Plan IA")
        self.btn_header_ai_plan.setToolTip(
            "Configura tu proveedor de IA (Gemini / OpenAI / Claude), tu plan y tu API Key."
        )
        self.btn_header_ai_plan.clicked.connect(self.open_ai_config_dialog)

        self.btn_update_available = QPushButton("")
        self.btn_update_available.setVisible(False)
        self.btn_update_available.setToolTip("Hay una nueva versión disponible en GitHub Releases.")
        self.btn_update_available.clicked.connect(self.open_update_dialog)

        self.btn_font_scale = QPushButton("A+")
        self.btn_font_scale.setObjectName("secondaryBtn")
        self.btn_font_scale.setCheckable(True)
        self.btn_font_scale.setToolTip(
            "Alterna entre tamaño de letra Normal y Grande para mejorar la legibilidad."
        )
        self.btn_font_scale.toggled.connect(self.toggle_font_scale)

        self._update_ai_badge()
        top_bar.addWidget(self.brand_logo)
        top_bar.addStretch(1)
        top_bar.addWidget(self.ai_badge)
        top_bar.addWidget(self.theme_combo)
        top_bar.addWidget(self.lang_combo)
        top_bar.addWidget(self.btn_font_scale)
        top_bar.addWidget(self.btn_specs)
        top_bar.addWidget(self.btn_env_check)
        top_bar.addWidget(self.btn_header_ai_plan)
        top_bar.addWidget(self.btn_update_available)
        root_layout.addLayout(top_bar)

        self.status_bar_label = QLabel(tr("ready"))
        self.status_bar_label.setMinimumHeight(22)
        self.status_bar_label.setStyleSheet("color: #d4c8f2; font-size: 12.5px;")

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dashboard_tab(), tr("tab_dashboard"))
        self.tabs.addTab(self._build_startup_tab(), tr("tab_startup"))
        self.network_tab = NetworkTab(policy=self.policy)
        self.network_tab.status_message.connect(self.status_bar_label.setText)
        self.tabs.addTab(self.network_tab, tr("tab_network"))

        self.integrity_tab = IntegrityTab(policy=self.policy)
        self.integrity_tab.status_message.connect(self.status_bar_label.setText)
        self.integrity_tab.ask_ai_requested.connect(self.ask_custom_chat_prompt)
        self.tabs.addTab(self.integrity_tab, tr("tab_integrity"))

        self.services_tab = ServicesOptimizationTab(policy=self.policy)
        self.services_tab.status_message.connect(self.status_bar_label.setText)
        self.tabs.addTab(self.services_tab, tr("tab_services"))

        self.presets_tab = PresetsTab(
            policy=self.policy,
            settings=self.settings,
            provider_getter=lambda: self.chat_engine.provider,
        )
        self.presets_tab.status_message.connect(self.status_bar_label.setText)
        self.tabs.addTab(self.presets_tab, tr("tab_presets"))

        self.btn_chat_toggle = QPushButton("💬\nC\nH\nA\nT")
        self.btn_chat_toggle.setObjectName("chatToggleBtn")
        self.btn_chat_toggle.setFixedWidth(38)
        self.btn_chat_toggle.setToolTip("Desplegar / ocultar Chat IA lateral (Ctrl+L)")
        self.btn_chat_toggle.setAccessibleName("Desplegar u ocultar chat lateral")
        self.btn_chat_toggle.clicked.connect(lambda: self.toggle_chat_drawer())

        self.chat_drawer = self._build_chat_drawer()
        self.chat_drawer.setMaximumWidth(0)

        content_row = QHBoxLayout()
        content_row.setSpacing(8)
        content_row.addWidget(self.tabs, 1)
        content_row.addWidget(self.btn_chat_toggle)
        content_row.addWidget(self.chat_drawer)
        root_layout.addLayout(content_row, 1)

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
        self.cpu_gauge.setToolTip(
            "Uso actual del procesador y núcleos físicos/lógicos. "
            "Se pone en coral si supera el umbral de alerta."
        )
        self.ram_gauge = RadialGauge("Memoria RAM", alert_threshold=self.settings.ram_alert_threshold)
        self.ram_gauge.setToolTip(
            "Memoria RAM ocupada frente al total. Si supera el 85%, cerrar pestañas "
            "o apps pesadas evita tirones en juegos."
        )
        self.disk_gauge = RadialGauge("Disco Principal", alert_threshold=self.settings.disk_alert_threshold)
        self.disk_gauge.setToolTip(
            "Espacio ocupado en tu unidad principal. Mantener al menos un 15-20% libre "
            "ayuda a que Windows y el SSD rindan bien."
        )
        self.gpu_gauge = RadialGauge("GPU", alert_threshold=90)
        self.gpu_gauge.setToolTip(
            "Uso actual de tu tarjeta gráfica (GPU), memoria VRAM ocupada y temperatura."
        )
        gauges_row.addWidget(self.cpu_gauge)
        gauges_row.addWidget(self.ram_gauge)
        gauges_row.addWidget(self.disk_gauge)
        gauges_row.addWidget(self.gpu_gauge)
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
        self.btn_refresh.setToolTip("Refresca al instante los diales de CPU, RAM, disco y la lista de procesos.")
        self.btn_refresh.clicked.connect(self.refresh_metrics)

        self.btn_dry_clean = QPushButton("Vista previa limpieza")
        self.btn_dry_clean.setObjectName("secondaryBtn")
        self.btn_dry_clean.setToolTip(
            "Escanea archivos temporales seguros (>24h) y calcula cuánto espacio puedes liberar sin borrar nada."
        )
        self.btn_dry_clean.clicked.connect(lambda: self.run_cleanup(dry_run=True))

        self.btn_clean = QPushButton("Limpiar temporales")
        self.btn_clean.setObjectName("primaryBtn")
        self.btn_clean.setToolTip(
            "Elimina solo archivos temporales seguros en lista blanca (>24h). Nunca toca tus documentos personales."
        )
        self.btn_clean.clicked.connect(lambda: self.run_cleanup(dry_run=False))

        self.btn_optimize = QPushButton("Optimizar apps y sugerencias")
        self.btn_optimize.setObjectName("secondaryBtn")
        self.btn_optimize.setToolTip(
            "Abre el chat con Gemini para analizar tus apps activas (Chrome, Discord, juegos) "
            "y sugerir ajustes o alternativas más ligeras."
        )
        self.btn_optimize.clicked.connect(self.ask_software_optimization)

        actions_row.addWidget(self.btn_refresh)
        actions_row.addWidget(self.btn_dry_clean)
        actions_row.addWidget(self.btn_clean)
        actions_row.addWidget(self.btn_optimize)
        layout.addLayout(actions_row)

        self.dashboard_loader = LoadingBanner()
        layout.addWidget(self.dashboard_loader)

        self.lbl_proc_title = QLabel(tr("top_procs_title"))
        self.lbl_proc_title.setStyleSheet("font-weight: 700; color: #ffd8b3; margin-top: 2px;")
        layout.addWidget(self.lbl_proc_title)

        self.proc_table = QTableWidget(0, 4)
        self.proc_table.setHorizontalHeaderLabels(
            [tr("col_process"), "PID", tr("col_ram_mb"), tr("col_ram_pct")]
        )
        self.proc_table.setToolTip(
            "Procesos que más RAM consumen ahora mismo. Los procesos críticos de Windows "
            "y herramientas de undervolt (ThrottleStop, XTU) están siempre protegidos."
        )
        configure_table_columns(self.proc_table, stretch_col=0)
        self.proc_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.proc_table)

        return page

    def _build_startup_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        self.lbl_startup_info = QLabel(tr("startup_info"))
        self.lbl_startup_info.setWordWrap(True)
        self.lbl_startup_info.setStyleSheet("color: #c7b8e8;")

        self.btn_reload_startup = QPushButton(tr("btn_reload_startup"))
        self.btn_reload_startup.setObjectName("secondaryBtn")
        self.btn_reload_startup.clicked.connect(lambda: self.refresh_startup_apps())

        top_row.addWidget(self.lbl_startup_info, 1)
        top_row.addWidget(self.btn_reload_startup)
        layout.addLayout(top_row)

        self.startup_table = QTableWidget(0, 4)
        self.startup_table.setHorizontalHeaderLabels(
            [tr("col_app"), tr("col_status"), tr("col_command"), tr("col_action")]
        )
        configure_table_columns(self.startup_table, stretch_col=2)
        layout.addWidget(self.startup_table)

        self.refresh_startup_apps()
        return page

    def _build_chat_drawer(self) -> QFrame:
        drawer = QFrame()
        drawer.setObjectName("chatDrawer")
        layout = QVBoxLayout(drawer)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self._chat_chips: list[QPushButton] = []
        chips_grid = QGridLayout()
        chips_grid.setSpacing(6)
        quick_prompts = [
            ("chip_status", "estado"),
            ("chip_opt_apps", "Analiza las aplicaciones activas que más consumen en mi PC y sugiéreme cómo optimizarlas."),
            ("chip_opt_games", "Dame ajustes concretos para que mis juegos rindan mejor y consuman lo mínimo respetando mi configuración térmica."),
            ("chip_net_diag", "Haz un diagnóstico rápido de mi red (latencia al router, Internet y procesos con más conexiones) y dime si hay algún cuello de botella."),
        ]
        for idx, (label_key, prompt) in enumerate(quick_prompts):
            chip = QPushButton(tr(label_key))
            chip.setObjectName("chipBtn")
            chip.clicked.connect(lambda _checked=False, p=prompt: self.send_preset_message(p))
            self._chat_chips.append(chip)
            chips_grid.addWidget(chip, idx // 2, idx % 2)
        layout.addLayout(chips_grid)

        self.chat_feed = ChatFeed()
        self.chat_feed.add_message("PC Assistant", tr("chat_welcome"), is_user=False)
        layout.addWidget(self.chat_feed, 1)

        # Compositor inferior: entrada de mensaje + barra discreta de modelo y acciones de IA
        self.chat_composer = QFrame()
        self.chat_composer.setObjectName("chatComposer")
        composer_layout = QVBoxLayout(self.chat_composer)
        composer_layout.setContentsMargins(8, 8, 8, 6)
        composer_layout.setSpacing(6)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.chat_input = QLineEdit()
        chip_keys = ("chip_status", "chip_opt_apps", "chip_opt_games", "chip_net_diag")
        for chip, key in zip(self._chat_chips, chip_keys):
            chip.setText(tr(key))
        self.chat_input.setPlaceholderText(tr("chat_placeholder"))
        self.chat_input.returnPressed.connect(self.send_chat_message)

        self.btn_send = QPushButton(tr("btn_send"))
        self.btn_send.setObjectName("primaryBtn")
        self.btn_send.clicked.connect(self.send_chat_message)

        input_row.addWidget(self.chat_input, 1)
        input_row.addWidget(self.btn_send)
        composer_layout.addLayout(input_row)

        ai_footer = QHBoxLayout()
        ai_footer.setSpacing(6)
        self.lbl_model_prefix = QLabel(tr("lbl_model"))
        self.lbl_model_prefix.setObjectName("chatModelLabel")
        self.model_combo = QComboBox()
        self.model_combo.setObjectName("chatModelCombo")
        self.model_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.setMinimumContentsLength(10)
        self.model_combo.setToolTip("Modelos disponibles para el proveedor activo. Cambiar aquí lo aplica al instante.")
        self._populate_model_combo()
        self.model_combo.currentTextChanged.connect(self._on_model_selected)

        self.btn_ai_config = QPushButton(tr("btn_config_ai_short"))
        self.btn_ai_config.setObjectName("chatMiniBtn")
        self.btn_ai_config.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_ai_config.setToolTip("Elige proveedor (Gemini/OpenAI/Claude/Groq/Ollama), tu plan y pega tu API Key fácilmente.")
        self.btn_ai_config.clicked.connect(self.open_ai_config_dialog)

        self.btn_clear_chat = QPushButton(tr("btn_clear_chat"))
        self.btn_clear_chat.setObjectName("chatMiniBtn")
        self.btn_clear_chat.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_clear_chat.setToolTip("Borra las burbujas visibles y reinicia el historial de la conversación.")
        self.btn_clear_chat.clicked.connect(self.clear_chat_conversation)

        ai_footer.addWidget(self.lbl_model_prefix)
        ai_footer.addWidget(self.model_combo, 1)
        ai_footer.addWidget(self.btn_ai_config)
        ai_footer.addWidget(self.btn_clear_chat)
        composer_layout.addLayout(ai_footer)

        layout.addWidget(self.chat_composer)
        return drawer

    def toggle_chat_drawer(self, open_drawer: bool | None = None) -> None:
        """Despliega o repliega el panel lateral del Chat hacia la derecha con animación suave."""
        target = (not self._chat_open) if open_drawer is None else bool(open_drawer)
        if target == self._chat_open:
            return
        self._chat_open = target
        drawer_width = 430

        start_w = self.chat_drawer.maximumWidth()
        end_w = drawer_width if target else 0
        self.btn_chat_toggle.setText("❯" if target else "💬\nC\nH\nA\nT")

        anim = QPropertyAnimation(self.chat_drawer, b"maximumWidth", self)
        anim.setDuration(220)
        anim.setStartValue(start_w)
        anim.setEndValue(end_w)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._drawer_anim = anim
        anim.start()

        if not self.isMaximized():
            screen = QApplication.primaryScreen()
            max_avail = screen.availableGeometry().width() - 40 if screen else 1600
            if target:
                self.resize(min(max_avail, self.width() + drawer_width), self.height())
            else:
                self.resize(max(self.minimumWidth(), self.width() - drawer_width), self.height())

        if target:
            self.chat_input.setFocus()

    def open_chat_drawer(self) -> None:
        """Abre la ventana principal si estaba oculta y despliega el Chat lateral."""
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.toggle_chat_drawer(True)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.open_tab(0))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.open_tab(1))
        QShortcut(QKeySequence("Ctrl+3"), self, activated=lambda: self.open_tab(2))
        QShortcut(QKeySequence("Ctrl+4"), self, activated=lambda: self.open_tab(3))
        QShortcut(QKeySequence("Ctrl+5"), self, activated=lambda: self.open_tab(4))
        QShortcut(QKeySequence("Ctrl+6"), self, activated=lambda: self.open_tab(5))
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.open_chat_drawer)
        QShortcut(QKeySequence("F5"), self, activated=self._refresh_current_tab)

    def _refresh_current_tab(self) -> None:
        idx = self.tabs.currentIndex()
        if idx == 1:
            self.refresh_startup_apps()
        elif idx == 2:
            self.network_tab.refresh_network()
        elif idx == 4:
            self.services_tab.refresh_overview()
        else:
            self.refresh_metrics()

    def _on_theme_changed(self) -> None:
        key = str(self.theme_combo.currentData() or "purple_orange")
        save_theme_setting(key)
        self.settings.app_theme = key
        self.apply_theme(key)

    def apply_theme(self, theme_key: str, large_font: bool | None = None) -> None:
        """Aplica una paleta suave a la vista y actualiza estilos y radiales en vivo."""
        if large_font is not None:
            self._large_font = large_font
        self._current_theme = theme_key if theme_key in THEMES else "purple_orange"
        palette = get_theme(self._current_theme)
        self.setStyleSheet(build_stylesheet(palette, large_font=self._large_font))

        for gauge in (self.cpu_gauge, self.ram_gauge, self.disk_gauge, self.gpu_gauge):
            gauge.set_palette_colors(
                card_bg=palette.card,
                border=palette.border,
                track=palette.gauge_track,
                accent=palette.accent,
                alert=palette.alert,
                title_color=palette.text_muted,
                value_color=palette.text,
                subtitle_color=palette.text_muted,
            )
        self.brand_logo.set_palette_colors(
            bg_hex=palette.bg,
            surface_hex=palette.card,
            accent_hex=palette.accent,
            text_hex=palette.text,
            muted_hex=palette.text_muted,
        )
        self.setWindowIcon(
            create_brand_icon(
                bg_hex=palette.bg,
                surface_hex=palette.card,
                accent_hex=palette.accent,
                text_hex=palette.text,
            )
        )
        self.status_bar_label.setStyleSheet(f"color: {palette.text_muted}; font-size: 12.5px;")
        self.network_tab.apply_theme(palette)
        self._update_ai_badge()

    def toggle_font_scale(self, large: bool) -> None:
        """Alterna entre tamaño de letra Normal y Grande para mayor accesibilidad."""
        self.btn_font_scale.setText("A-" if large else "A+")
        self.apply_theme(self._current_theme, large_font=large)

    def _on_language_changed(self) -> None:
        code = str(self.lang_combo.currentData() or "es")
        set_language(code)
        save_language_setting(code)
        self.apply_translations()

    def apply_translations(self) -> None:
        """Aplica el idioma activo en tiempo real sin reiniciar la app."""
        self.setWindowTitle(tr("window_title"))
        self.tabs.setTabText(0, tr("tab_dashboard"))
        self.tabs.setTabText(1, tr("tab_startup"))
        self.tabs.setTabText(2, tr("tab_network"))
        self.tabs.setTabText(3, tr("tab_integrity"))
        self.tabs.setTabText(4, tr("tab_services"))
        self.tabs.setTabText(5, tr("tab_presets"))
        self.btn_refresh.setText(tr("btn_refresh"))
        self.btn_dry_clean.setText(tr("btn_dry_clean"))
        self.btn_clean.setText(tr("btn_clean"))
        self.btn_optimize.setText(tr("btn_optimize"))
        self.lbl_model_prefix.setText(tr("lbl_model"))
        self.btn_ai_config.setText(tr("btn_config_ai_short"))
        self.btn_clear_chat.setText(tr("btn_clear_chat"))
        self.btn_specs.setText(tr("btn_specs"))
        self.btn_send.setText(tr("btn_send"))
        chip_keys = ("chip_status", "chip_opt_apps", "chip_opt_games", "chip_net_diag")
        for chip, key in zip(self._chat_chips, chip_keys):
            chip.setText(tr(key))
        self.chat_input.setPlaceholderText(tr("chat_placeholder"))
        self.status_bar_label.setText(tr("ready"))
        self.lbl_proc_title.setText(tr("top_procs_title"))
        self.proc_table.setHorizontalHeaderLabels(
            [tr("col_process"), "PID", tr("col_ram_mb"), tr("col_ram_pct")]
        )
        self.lbl_startup_info.setText(tr("startup_info"))
        self.btn_reload_startup.setText(tr("btn_reload_startup"))
        self.startup_table.setHorizontalHeaderLabels(
            [tr("col_app"), tr("col_status"), tr("col_command"), tr("col_action")]
        )
        if self._last_startup_apps:
            self.refresh_startup_apps(self._last_startup_apps)
        self.network_tab.apply_translations()
        self.integrity_tab.apply_translations()
        self.services_tab.apply_translations()
        self.presets_tab.apply_translations()
        if self._latest_update_info and self._latest_update_info.has_update:
            self.btn_update_available.setText(
                tr("upd_badge_fmt").format(ver=self._latest_update_info.latest_version)
            )
        self._update_ai_badge()

    def clear_chat_conversation(self) -> None:
        self.chat_feed.clear_messages()
        self.chat_engine.history.clear()
        self.chat_feed.add_message("PC Assistant", tr("chat_welcome"), is_user=False)
        self.status_bar_label.setText(tr("status_chat_cleared"))

    def _toggle_ai_pulse(self) -> None:
        self._ai_pulse_state = not self._ai_pulse_state
        if self._ai_pulse_state:
            self.btn_header_ai_plan.setStyleSheet(
                "QPushButton { background-color: #ffb36b; color: #180f28; border: 2px solid #fff7ef; "
                "border-radius: 12px; padding: 6px 14px; font-size: 12.5px; font-weight: 800; }"
            )
        else:
            self.btn_header_ai_plan.setStyleSheet(
                "QPushButton { background-color: #2e1e4a; color: #ffd8b3; border: 2px solid #ffb36b; "
                "border-radius: 12px; padding: 6px 14px; font-size: 12.5px; font-weight: 700; }"
            )

    def _update_ai_badge(self) -> None:
        if self.chat_engine.is_ai_ready():
            self._ai_pulse_timer.stop()
            self.ai_badge.setText(f"● {self.settings.ai_provider.capitalize()} · {self.settings.ai_model}")
            self.ai_badge.setStyleSheet(
                "background-color: #1f2e29; color: #a7f3d0; border: 1px solid #2f5c43; "
                "border-radius: 12px; padding: 5px 12px; font-size: 12px; font-weight: 700;"
            )
            self.btn_header_ai_plan.setText(tr("btn_ai_plan"))
            self.btn_header_ai_plan.setStyleSheet(
                "QPushButton { background-color: #24193b; color: #f3ecff; border: 1px solid #3e2c64; "
                "border-radius: 12px; padding: 6px 14px; font-size: 12.5px; font-weight: 600; }"
                "QPushButton:hover { background-color: #312250; border-color: #ffb36b; }"
            )
            self.btn_env_check.setText(tr("btn_env_ok"))
        else:
            self.ai_badge.setText(tr("badge_no_ai"))
            self.ai_badge.setStyleSheet(
                "background-color: #3b1e36; color: #ffd8b3; border: 1px solid #ffb36b; "
                "border-radius: 12px; padding: 5px 12px; font-size: 12px; font-weight: 700;"
            )
            self.btn_header_ai_plan.setText(tr("btn_ai_activate"))
            self.btn_env_check.setText(tr("btn_env_warn"))
            self._ai_pulse_state = False
            self._toggle_ai_pulse()
            self._ai_pulse_timer.start()

    def _populate_model_combo(self) -> None:
        models = discover_available_models(self.settings, query_remote=False)
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(self.settings.ai_model)
        self.model_combo.blockSignals(False)

    def _on_model_selected(self, model_name: str) -> None:
        clean = model_name.strip()
        if not clean or clean == self.settings.ai_model:
            return
        save_ai_settings(
            provider=self.settings.ai_provider,
            model=clean,
            api_key=get_provider_api_key(self.settings),
            base_url=self.settings.ai_base_url,
        )
        self.settings = get_settings()
        self.chat_engine.reconfigure(self.settings)
        self._update_ai_badge()
        self.status_bar_label.setText(f"Modelo IA cambiado a {clean}.")

    def open_specs_dialog(self) -> None:
        dlg = SystemSpecsDialog(main_window=self, auto_load=True, parent=self)
        dlg.exec()

    def open_env_check_dialog(self) -> None:
        dlg = EnvironmentCheckDialog(main_window=self, parent=self)
        dlg.exec()

    def open_ai_config_dialog(self) -> None:
        dlg = AIConfigDialog(settings=self.settings, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.settings = get_settings()
            self.chat_engine.reconfigure(self.settings)
            self._populate_model_combo()
            self._update_ai_badge()
            self.status_bar_label.setText(
                f"Configuración IA actualizada: {self.settings.ai_provider} · {self.settings.ai_model}"
            )

    def start_monitoring(self) -> None:
        self.refresh_metrics()
        self._refresh_timer.start()
        QTimer.singleShot(2500, self.check_updates_async)

    def check_updates_async(self, manual: bool = False) -> None:
        worker = _UpdateCheckWorker(manual=manual)
        worker.finished_info.connect(self._on_update_check_done)
        self._track_worker(worker)
        worker.start()

    def _on_update_check_done(self, info: UpdateInfo | None, manual: bool) -> None:
        if info is None:
            if manual:
                QMessageBox.information(self, "Actualizaciones", "No se pudo conectar con GitHub Releases.")
            return
        self._latest_update_info = info
        if info.has_update:
            self.btn_update_available.setText(tr("upd_badge_fmt").format(ver=info.latest_version))
            self.btn_update_available.setVisible(True)
            if manual:
                self.open_update_dialog()
        elif manual:
            QMessageBox.information(
                self,
                "Actualizaciones",
                tr("upd_up_to_date").format(ver=info.current_version),
            )

    def open_update_dialog(self) -> None:
        if self._latest_update_info is None:
            return
        dlg = UpdateDialog(
            info=self._latest_update_info,
            on_restart_requested=self.quit_for_update,
            parent=self,
        )
        dlg.exec()

    def stop_monitoring(self) -> None:
        self._refresh_timer.stop()

    def open_tab(self, index: int) -> None:
        if index >= self.tabs.count():
            self.open_chat_drawer()
            return
        self.tabs.setCurrentIndex(index)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if index == 1:
            self.refresh_startup_apps()
        elif index == 2:
            self.network_tab.refresh_network()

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
            self.disk_gauge.set_metrics(main_disk.percent, tr("disk_free_fmt").format(gb=main_disk.free_gb))

        if snap.gpu and snap.gpu.available:
            used_gb = snap.gpu.vram_used_mb / 1024.0
            total_gb = snap.gpu.vram_total_mb / 1024.0
            temp_part = f" · {snap.gpu.temp_c:.0f}°C" if snap.gpu.temp_c is not None else ""
            self.gpu_gauge.set_metrics(snap.gpu.util_percent, f"{used_gb:.1f}/{total_gb:.1f} GB{temp_part}")
        else:
            self.gpu_gauge.set_metrics(0.0, tr("gpu_not_detected"))

        if snap.alerts:
            self.alert_label.setText(tr("status_alerts_prefix") + "  ·  ".join(snap.alerts))
            self.alert_label.setStyleSheet(
                "background-color: #361a2d; color: #ff9999; border: 1px solid #6e2c4a; "
                "border-radius: 12px; padding: 8px 14px; font-weight: 600;"
            )
        else:
            self.alert_label.setText(tr("status_healthy"))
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

        self.status_bar_label.setText(tr("status_metrics_updated"))
        self.snapshot_updated.emit(snap)

    def refresh_startup_apps(self, apps: list[StartupApp] | None = None) -> None:
        """Recarga la tabla interactiva de aplicaciones al inicio de Windows."""
        items = apps if apps is not None else list_startup_apps()
        self._last_startup_apps = list(items)
        self.startup_table.setRowCount(len(items))
        for row, app in enumerate(items):
            self.startup_table.setRowHeight(row, 42)
            self.startup_table.setItem(row, 0, QTableWidgetItem(app.name))
            status_item = QTableWidgetItem(tr("state_active") if app.enabled else tr("state_disabled"))
            self.startup_table.setItem(row, 1, status_item)
            self.startup_table.setItem(row, 2, QTableWidgetItem(app.command))

            btn = QPushButton(tr("btn_disable") if app.enabled else tr("btn_enable"))
            btn.setObjectName("disableBtn" if app.enabled else "enableBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setAccessibleName(
                f"{'Desactivar' if app.enabled else 'Activar'} {app.name} en el inicio de Windows"
            )
            target_enable = not app.enabled
            btn.clicked.connect(
                lambda _checked=False, name=app.name, en=target_enable: self.toggle_startup_app(name, en)
            )
            self.startup_table.setCellWidget(row, 3, btn)

        self.status_bar_label.setText(tr("status_startup_count").format(count=len(items)))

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
        if dry_run:
            self.btn_dry_clean.setText("Escaneando...")
            banner_msg = "Escaneando archivos temporales seguros..."
            mode_text = "escaneando temporales (dry-run)..."
        else:
            self.btn_clean.setText("Limpiando...")
            banner_msg = "Limpiando archivos temporales seguros..."
            mode_text = "limpiando temporales seguros..."
        self.dashboard_loader.start(banner_msg)
        self.status_bar_label.setText(f"Ejecutando: {mode_text}")

        worker = CleanupWorker(self.settings, self.policy, dry_run=dry_run)
        worker.finished_cleanup.connect(self._on_cleanup_done)
        worker.failed.connect(self._on_cleanup_error)
        self._track_worker(worker)
        worker.start()

    def _on_cleanup_done(self, result: CleanupResult) -> None:
        self.dashboard_loader.stop()
        self.btn_clean.setEnabled(True)
        self.btn_dry_clean.setEnabled(True)
        self.btn_dry_clean.setText("Vista previa limpieza")
        self.btn_clean.setText("Limpiar temporales")
        mb = round(result.bytes_freed / (1024**2), 2)
        prefix = "Vista previa" if result.dry_run else "Limpieza completada"
        msg = f"{prefix}: {len(result.deleted_files)} archivo(s), {mb} MB (omitidos: {len(result.skipped_files)})."
        self.status_bar_label.setText(msg)
        self.chat_feed.add_message("PC Assistant", msg, is_user=False)
        self.cleanup_finished.emit(msg)
        if not result.dry_run:
            self.refresh_metrics()

    def _on_cleanup_error(self, err: str) -> None:
        self.dashboard_loader.stop()
        self.btn_clean.setEnabled(True)
        self.btn_dry_clean.setEnabled(True)
        self.btn_dry_clean.setText("Vista previa limpieza")
        self.btn_clean.setText("Limpiar temporales")
        self.status_bar_label.setText(f"Error en limpieza: {err}")

    def ask_software_optimization(self) -> None:
        """Abre el chat y pide un análisis de optimización y alternativas ligeras."""
        self.open_chat_drawer()
        self.send_preset_message(
            "Analiza las aplicaciones que más consumen ahora en mi PC y sugiéreme cómo optimizarlas "
            "(juegos, Discord, Chrome u otras) y si existen alternativas más ligeras."
        )

    def ask_custom_chat_prompt(self, prompt: str) -> None:
        """Abre el chat lateral y envía una consulta contextual generada desde otra pestaña."""
        self.open_chat_drawer()
        self.send_preset_message(prompt)

    def send_preset_message(self, prompt: str) -> None:
        self.chat_input.setText(prompt)
        self.send_chat_message()

    def send_chat_message(self) -> None:
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        self.chat_feed.add_message(tr("chat_you"), text, is_user=True)
        self.chat_feed.show_typing(tr("chat_thinking"))
        self.chat_input.setEnabled(False)
        self.btn_send.setEnabled(False)
        for chip in self._chat_chips:
            chip.setEnabled(False)
        self.btn_send.setText(tr("status_thinking"))
        self.status_bar_label.setText(tr("status_thinking"))

        worker = ChatWorker(text, self.chat_engine)
        worker.finished_reply.connect(self._on_chat_reply)
        worker.failed.connect(self._on_chat_error)
        self._track_worker(worker)
        worker.start()

    def _on_chat_reply(self, reply: ChatResponse) -> None:
        self.chat_feed.hide_typing()
        self.btn_send.setEnabled(True)
        for chip in self._chat_chips:
            chip.setEnabled(True)
        self.btn_send.setText(tr("btn_send"))
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()
        self.status_bar_label.setText(tr("ready"))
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
        self.chat_feed.hide_typing()
        self.btn_send.setEnabled(True)
        for chip in self._chat_chips:
            chip.setEnabled(True)
        self.btn_send.setText(tr("btn_send"))
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()
        self.status_bar_label.setText(tr("status_chat_error"))
        self.chat_feed.add_message("PC Assistant", f"Error: {err}", is_user=False)

    def quit_for_update(self) -> None:
        """Cierra la aplicación y la bandeja por completo para permitir reemplazar el .exe."""
        self.prepare_for_quit()
        self.quit_requested.emit()
        app = QApplication.instance()
        if app is not None:
            app.quit()
        if getattr(sys, "frozen", False):
            QTimer.singleShot(400, lambda: os._exit(0))

    def prepare_for_quit(self) -> None:
        self._force_quit = True
        self._ai_pulse_timer.stop()
        self.chat_feed.hide_typing()
        self.stop_monitoring()
        self.network_tab.shutdown_workers()
        self.integrity_tab.shutdown_workers()
        self.services_tab.shutdown_workers()
        for worker in list(self._workers):
            if hasattr(worker, "isRunning") and worker.isRunning():  # type: ignore[attr-defined]
                worker.requestInterruption()  # type: ignore[attr-defined]
                worker.wait(500)  # type: ignore[attr-defined]
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.minimize_to_tray and not self._force_quit:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("Cerrar PC Assistant")
            box.setText(
                "¿Quieres cerrar PC Assistant por completo o dejarlo minimizado en la bandeja del sistema?"
            )
            btn_quit = box.addButton("Cerrar completamente", QMessageBox.ButtonRole.AcceptRole)
            btn_tray = box.addButton("Minimizar a la bandeja", QMessageBox.ButtonRole.ActionRole)
            btn_cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(btn_cancel)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_quit:
                self._force_quit = True
                self.chat_feed.hide_typing()
                self.stop_monitoring()
                event.accept()
                self.quit_requested.emit()
                return
            if clicked == btn_tray:
                event.ignore()
                self.hide()
                return
            event.ignore()
            return
        self.stop_monitoring()
        event.accept()
