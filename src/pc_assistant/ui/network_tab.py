"""Pestaña 'Red' (v0.3a): velocidad, diagnóstico 2 saltos, dispositivos LAN, Wi-Fi y gaming."""

from __future__ import annotations

import time
import webbrowser

import psutil
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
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
from pc_assistant.network.credentials import (
    delete_router_credentials,
    has_router_credentials,
    load_router_config,
    load_router_password,
    save_router_credentials,
)
from pc_assistant.network.devices import LanDevice, save_device_alias, scan_lan_devices
from pc_assistant.network.monitor import (
    NetworkSnapshot,
    SpeedTestResult,
    WifiScanResult,
    collect_network_snapshot,
    diagnose_bottleneck,
    get_active_adapter_info,
    list_network_adapters,
    run_speedtest,
    scan_wifi_channels,
)
from pc_assistant.network.optimizer import (
    DnsBenchmarkEntry,
    benchmark_dns,
    execute_change_dns,
    execute_nic_gaming_optimization,
    execute_restore_network_backup,
    flush_dns,
    get_last_elevated_error,
    plan_change_dns,
    plan_nic_gaming_optimization,
    plan_restore_network_backup,
)
from pc_assistant.network.router_adapter import (
    ROUTER_PROFILES,
    GenericHttpRouterAdapter,
    build_configured_router_adapter,
    execute_toggle_device_block,
    plan_toggle_device_block,
)
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.ui.widgets import LoadingBanner, NetworkSparklineWidget, configure_table_columns


class _AdaptersWorker(QThread):
    finished_data = Signal(object, object)

    def run(self) -> None:
        try:
            adapters = list_network_adapters()
            active_info = get_active_adapter_info()
            self.finished_data.emit(adapters, active_info)
        except Exception:  # pragma: no cover
            self.finished_data.emit([], {})


class _RouterTestWorker(QThread):
    finished_result = Signal(bool, str)

    def __init__(self, adapter: GenericHttpRouterAdapter) -> None:
        super().__init__()
        self._adapter = adapter

    def run(self) -> None:
        ok, msg = self._adapter.test_connection()
        self.finished_result.emit(ok, msg)


class _NetworkSnapshotWorker(QThread):
    finished_data = Signal(object)
    failed = Signal(str)

    def __init__(self, adapter_name: str | None = None) -> None:
        super().__init__()
        self._adapter_name = adapter_name

    def run(self) -> None:
        try:
            self.finished_data.emit(collect_network_snapshot(include_ping=True, adapter_name=self._adapter_name))
        except Exception as exc:  # pragma: no cover
            self.failed.emit(str(exc))


class _SpeedTestWorker(QThread):
    finished_data = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.finished_data.emit(run_speedtest())
        except Exception as exc:  # pragma: no cover
            self.failed.emit(str(exc))


class _DevicesWorker(QThread):
    finished_data = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.finished_data.emit(scan_lan_devices(active_sweep=True))
        except Exception as exc:  # pragma: no cover
            self.failed.emit(str(exc))


class _WifiDnsWorker(QThread):
    finished_data = Signal(object, object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            wifi = scan_wifi_channels()
            dns = benchmark_dns()
            self.finished_data.emit(wifi, dns)
        except Exception as exc:  # pragma: no cover
            self.failed.emit(str(exc))


class RouterConfigDialog(QDialog):
    """Diálogo seguro para guardar credenciales del router en Windows Credential Manager."""

    def __init__(self, gateway_ip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("rtr_dlg_title"))
        self.resize(440, 290)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        info = QLabel(tr("rtr_dlg_info"))
        info.setWordWrap(True)
        info.setStyleSheet("color: #c7b8e8; font-size: 12px;")
        layout.addWidget(info)

        form = QFormLayout()
        form.setSpacing(8)

        cfg = load_router_config()
        default_url = cfg.url if cfg else f"http://{gateway_ip}"

        self.url_input = QLineEdit(default_url)
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(list(ROUTER_PROFILES))
        if cfg and cfg.profile in ROUTER_PROFILES:
            self.profile_combo.setCurrentText(cfg.profile)

        self.user_input = QLineEdit(cfg.username if cfg else "admin")
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_input.setPlaceholderText(tr("rtr_pass_ph"))
        if cfg:
            existing_pw = load_router_password(cfg.username)
            if existing_pw:
                self.pass_input.setText(existing_pw)

        pass_row = QWidget()
        pass_layout = QHBoxLayout(pass_row)
        pass_layout.setContentsMargins(0, 0, 0, 0)
        pass_layout.setSpacing(6)
        self._btn_toggle_pw = QPushButton(tr("btn_show"))
        self._btn_toggle_pw.setObjectName("secondaryBtn")
        self._btn_toggle_pw.setCheckable(True)
        self._btn_toggle_pw.toggled.connect(self._toggle_pw_visibility)
        pass_layout.addWidget(self.pass_input, 1)
        pass_layout.addWidget(self._btn_toggle_pw)

        form.addRow(tr("rtr_lbl_url"), self.url_input)
        form.addRow(tr("rtr_lbl_profile"), self.profile_combo)
        form.addRow(tr("rtr_lbl_user"), self.user_input)
        form.addRow(tr("rtr_lbl_pass"), pass_row)
        layout.addLayout(form)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #ffd8b3; font-size: 12px; font-weight: 600;")
        layout.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        self._btn_test = QPushButton(tr("rtr_btn_test"))
        self._btn_test.setObjectName("secondaryBtn")
        self._btn_test.clicked.connect(self._on_test)
        self._test_worker: _RouterTestWorker | None = None

        btn_save = QPushButton(tr("rtr_btn_save"))
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self._on_save)

        btn_delete = QPushButton(tr("rtr_btn_delete"))
        btn_delete.setObjectName("disableBtn")
        btn_delete.clicked.connect(self._on_delete)

        btn_close = QPushButton(tr("btn_close"))
        btn_close.setObjectName("secondaryBtn")
        btn_close.clicked.connect(self.accept)

        btns.addWidget(self._btn_test)
        btns.addWidget(btn_save)
        btns.addWidget(btn_delete)
        btns.addWidget(btn_close)
        layout.addLayout(btns)

    def _toggle_pw_visibility(self, checked: bool) -> None:
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)
        self._btn_toggle_pw.setText(tr("btn_hide") if checked else tr("btn_show"))

    def _on_test(self) -> None:
        if not self.url_input.text().strip():
            self.lbl_status.setStyleSheet("color: #ffb3b3; font-size: 12px; font-weight: 600;")
            self.lbl_status.setText("Introduce primero la URL del router.")
            return
        self._btn_test.setEnabled(False)
        self._btn_test.setText(tr("rtr_btn_testing"))
        self.lbl_status.setStyleSheet("color: #ffd8b3; font-size: 12px; font-weight: 600;")
        self.lbl_status.setText("Probando conexión con el router...")

        adapter = GenericHttpRouterAdapter(
            url=self.url_input.text(),
            username=self.user_input.text(),
            password=self.pass_input.text(),
            profile=self.profile_combo.currentText(),
        )
        self._test_worker = _RouterTestWorker(adapter)
        self._test_worker.finished_result.connect(self._on_test_finished)
        self._test_worker.start()

    def _on_test_finished(self, ok: bool, msg: str) -> None:
        self._btn_test.setEnabled(True)
        self._btn_test.setText(tr("rtr_btn_test"))
        self.lbl_status.setStyleSheet(
            f"color: {'#a7f3d0' if ok else '#ffb3b3'}; font-size: 12px; font-weight: 600;"
        )
        self.lbl_status.setText(msg)

    def _on_save(self) -> None:
        if not self.url_input.text().strip():
            self.lbl_status.setStyleSheet("color: #ffb3b3; font-size: 12px; font-weight: 600;")
            self.lbl_status.setText("La URL del router no puede estar vacía.")
            return
        save_router_credentials(
            url=self.url_input.text(),
            profile=self.profile_combo.currentText(),
            username=self.user_input.text(),
            password=self.pass_input.text(),
        )
        self.lbl_status.setStyleSheet("color: #a7f3d0; font-size: 12px; font-weight: 600;")
        self.lbl_status.setText("Credenciales guardadas en Windows Credential Manager.")

    def _on_delete(self) -> None:
        delete_router_credentials()
        self.pass_input.clear()
        self.lbl_status.setStyleSheet("color: #ffd8b3; font-size: 12px; font-weight: 600;")
        self.lbl_status.setText("Credenciales eliminadas del equipo.")


class NetworkTab(QWidget):
    """Pestaña completa de gestión, diagnóstico y optimización de red."""

    status_message = Signal(str)

    def __init__(self, policy: PolicyEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.policy = policy
        self._workers: list[object] = []
        self._gateway_ip = "192.168.1.1"
        self._adapter_name = "Ethernet"
        self._devices: list[LanDevice] = []
        self._last_net_snapshot: NetworkSnapshot | None = None
        self._adapters_count: int = 0
        self._last_io: tuple[int, int, float] | None = None
        self._live_net_timer = QTimer(self)
        self._live_net_timer.setInterval(1500)
        self._live_net_timer.timeout.connect(self._sample_live_traffic)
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
        lbl_v.setStyleSheet("color: #ffd8b3; font-size: 16px; font-weight: 800; border: none;")
        layout.addWidget(lbl_t)
        layout.addWidget(lbl_v)
        return card, lbl_t, lbl_v

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Selector dinámico de adaptador de red del equipo
        adapter_bar = QHBoxLayout()
        self.lbl_adapter_prefix = QLabel(tr("net_adapter"))
        self.lbl_adapter_prefix.setStyleSheet("color: #c7b8e8; font-weight: 600;")
        self.adapter_combo = QComboBox()
        self.adapter_combo.setToolTip(
            "Selecciona automáticamente tu adaptador de red activo en este ordenador."
        )
        self.btn_detect_adapters = QPushButton("↻ Detectar")
        self.btn_detect_adapters.setObjectName("secondaryBtn")
        self.btn_detect_adapters.setToolTip(
            "Vuelve a consultar a Windows los adaptadores de red activos de este ordenador."
        )
        self.btn_detect_adapters.clicked.connect(self.load_adapters_async)
        self.lbl_adapters_count = QLabel(tr("net_adapters_detecting"))
        self.lbl_adapters_count.setStyleSheet("color: #d4c8f2; font-size: 12px;")

        self._populate_adapters()
        self.adapter_combo.currentIndexChanged.connect(self._on_adapter_changed)
        adapter_bar.addWidget(self.lbl_adapter_prefix)
        adapter_bar.addWidget(self.adapter_combo, 1)
        adapter_bar.addWidget(self.btn_detect_adapters)
        adapter_bar.addWidget(self.lbl_adapters_count)
        root.addLayout(adapter_bar)

        # Tarjetas principales de estado de red
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        c_down, self.lbl_down_title, self.lbl_down = self._build_card(
            tr("net_card_down"),
            "--",
            "Tráfico instantáneo de descarga del PC (o resultado máximo tras pulsar 'Medir velocidad').",
        )
        c_up, self.lbl_up_title, self.lbl_up = self._build_card(
            tr("net_card_up"),
            "--",
            "Tráfico instantáneo de subida del PC (o resultado máximo tras pulsar 'Medir velocidad').",
        )
        c_rping, self.lbl_rping_title, self.lbl_router_ping = self._build_card(
            tr("net_card_rping"),
            "--",
            "Latencia local entre tu PC y el router. En Ethernet debe ser < 5 ms; si es alta, el problema es local.",
        )
        c_iping, self.lbl_iping_title, self.lbl_inet_ping = self._build_card(
            tr("net_card_iping"),
            "--",
            "Latencia externa hacia Internet (Cloudflare). Ayuda a aislar si el lag viene de tu red local o del operador.",
        )
        cards_row.addWidget(c_down)
        cards_row.addWidget(c_up)
        cards_row.addWidget(c_rping)
        cards_row.addWidget(c_iping)
        root.addLayout(cards_row)

        self.sparkline = NetworkSparklineWidget()
        root.addWidget(self.sparkline)

        self.lbl_diagnosis = QLabel(tr("net_diag_idle"))
        self.lbl_diagnosis.setWordWrap(True)
        self.lbl_diagnosis.setStyleSheet(
            "background-color: #1f1633; color: #ffd8b3; border: 1px solid #362559; "
            "border-radius: 12px; padding: 8px 14px; font-weight: 600;"
        )
        root.addWidget(self.lbl_diagnosis)

        # Barra de acciones rápidas
        actions = QHBoxLayout()
        actions.setSpacing(8)

        self.btn_refresh_net = QPushButton("Analizar red")
        self.btn_refresh_net.setObjectName("primaryBtn")
        self.btn_refresh_net.setToolTip(
            "Mide tráfico actual, ping al router y a Internet y lista los procesos con más conexiones activas."
        )
        self.btn_refresh_net.clicked.connect(self.refresh_network)

        self.btn_speedtest = QPushButton("Medir velocidad")
        self.btn_speedtest.setObjectName("secondaryBtn")
        self.btn_speedtest.setToolTip(
            "Ejecuta un test de velocidad real bajo demanda contra Cloudflare (bajada, subida y latencia)."
        )
        self.btn_speedtest.clicked.connect(self.run_speedtest_now)

        self.btn_open_router = QPushButton("Abrir panel del router")
        self.btn_open_router.setObjectName("secondaryBtn")
        self.btn_open_router.setToolTip("Abre en tu navegador la página de administración web de tu router.")
        self.btn_open_router.clicked.connect(self.open_router_panel)

        self.btn_config_router = QPushButton(self._router_button_label())
        self.btn_config_router.setObjectName("secondaryBtn")
        self.btn_config_router.setToolTip(
            "Guarda usuario y contraseña de tu router de forma cifrada en Windows Credential Manager."
        )
        self.btn_config_router.clicked.connect(self.open_router_config)

        for btn in (self.btn_refresh_net, self.btn_speedtest, self.btn_open_router, self.btn_config_router):
            btn.setMinimumHeight(38)

        actions.addWidget(self.btn_refresh_net)
        actions.addWidget(self.btn_speedtest)
        actions.addWidget(self.btn_open_router)
        actions.addWidget(self.btn_config_router)
        root.addLayout(actions)

        self.network_loader = LoadingBanner()
        root.addWidget(self.network_loader)

        # Sub-pestañas internas: Procesos / Dispositivos LAN / Wi-Fi y Optimizaciones Gaming
        self.subtabs = QTabWidget()
        self.subtabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.subtabs.addTab(self._build_processes_subtab(), "Tráfico y Procesos")
        self.subtabs.addTab(self._build_devices_subtab(), "Dispositivos LAN")
        self.subtabs.addTab(self._build_optimize_subtab(), "Wi-Fi y Optimizaciones")
        root.addWidget(self.subtabs, 1)

    def _build_processes_subtab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.lbl_adapter_meta = QLabel("Adaptador: -- | IP: -- | Puerta de enlace: -- | DNS: --")
        self.lbl_adapter_meta.setStyleSheet("color: #c7b8e8; font-size: 12.5px;")
        layout.addWidget(self.lbl_adapter_meta)

        self.net_proc_table = QTableWidget(0, 3)
        self.net_proc_table.setMinimumHeight(150)
        self.net_proc_table.setHorizontalHeaderLabels(["Proceso", "PID", "Conexiones activas"])
        configure_table_columns(self.net_proc_table, stretch_col=0)
        layout.addWidget(self.net_proc_table)
        return page

    def _build_devices_subtab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        bar = QHBoxLayout()
        lbl = QLabel(tr("net_devices_hint"))
        self.lbl_devices_hint = lbl
        lbl.setStyleSheet("color: #c7b8e8;")
        self.btn_scan_lan = QPushButton("Escanear red local")
        self.btn_scan_lan.setObjectName("primaryBtn")
        self.btn_scan_lan.setToolTip(
            "Busca todos los equipos conectados a tu red local (IP, MAC y fabricante) para detectar intrusos."
        )
        self.btn_scan_lan.clicked.connect(self.scan_devices_now)
        bar.addWidget(lbl, 1)
        bar.addWidget(self.btn_scan_lan)
        layout.addLayout(bar)

        self.devices_table = QTableWidget(0, 6)
        self.devices_table.setMinimumHeight(150)
        self.devices_table.setHorizontalHeaderLabels(["Alias", "IP", "MAC", "Fabricante", "Estado", "Acción"])
        configure_table_columns(self.devices_table, stretch_col=0)
        layout.addWidget(self.devices_table)
        return page

    def _build_optimize_subtab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        top_grid = QGridLayout()
        top_grid.setSpacing(8)
        self.btn_scan_wifi_dns = QPushButton("Analizar Wi-Fi y DNS")
        self.btn_scan_wifi_dns.setToolTip(
            "Escanea canales Wi-Fi cercanos para ver saturación y compara la latencia de Cloudflare, Google y Quad9."
        )
        self.btn_scan_wifi_dns.clicked.connect(self.scan_wifi_and_dns_now)

        self.btn_dns_cf = QPushButton("Aplicar DNS Cloudflare (1.1.1.1)")
        self.btn_dns_cf.setObjectName("secondaryBtn")
        self.btn_dns_cf.setToolTip(
            "Cambia tus DNS a Cloudflare (1.1.1.1 / 1.0.0.1) para acelerar la resolución de dominios. Guarda backup."
        )
        self.btn_dns_cf.clicked.connect(lambda: self.apply_dns_change("1.1.1.1", "1.0.0.1"))

        self.btn_gaming_nic = QPushButton("Optimizar tarjeta de red (Gaming)")
        self.btn_gaming_nic.setObjectName("primaryBtn")
        self.btn_gaming_nic.setToolTip(
            "Desactiva modos de ahorro de energía en tu tarjeta de red (Green Ethernet / Power Saving) "
            "para evitar micro-cortes o picos de ping. Requiere UAC y guarda backup."
        )
        self.btn_gaming_nic.clicked.connect(self.apply_nic_gaming_profile)

        self.btn_flush_dns = QPushButton("Vaciar caché DNS")
        self.btn_flush_dns.setObjectName("secondaryBtn")
        self.btn_flush_dns.setToolTip(
            "Limpia la caché DNS local de Windows (ipconfig /flushdns). Útil si alguna web no carga o cambió de IP."
        )
        self.btn_flush_dns.clicked.connect(self.run_flush_dns)

        self.btn_restore = QPushButton("Restaurar backup")
        self.btn_restore.setObjectName("secondaryBtn")
        self.btn_restore.setToolTip(
            "Revierte los cambios de DNS y ahorro de energía de la tarjeta de red a su estado original."
        )
        self.btn_restore.clicked.connect(self.restore_backup_now)

        for btn in (
            self.btn_scan_wifi_dns,
            self.btn_gaming_nic,
            self.btn_dns_cf,
            self.btn_flush_dns,
            self.btn_restore,
        ):
            btn.setMinimumHeight(38)

        top_grid.addWidget(self.btn_scan_wifi_dns, 0, 0)
        top_grid.addWidget(self.btn_gaming_nic, 0, 1)
        top_grid.addWidget(self.btn_dns_cf, 0, 2)
        top_grid.addWidget(self.btn_flush_dns, 1, 0)
        top_grid.addWidget(self.btn_restore, 1, 1)
        layout.addLayout(top_grid)

        self.lbl_opt_hint = QLabel(tr("net_opt_hint"))
        self.lbl_opt_hint.setStyleSheet("color: #a998cc; font-size: 12px;")
        layout.addWidget(self.lbl_opt_hint)

        self.lbl_wifi_summary = QLabel(tr("net_wifi_idle"))
        self.lbl_wifi_summary.setWordWrap(True)
        self.lbl_wifi_summary.setStyleSheet("color: #ffd8b3; font-weight: 600;")
        layout.addWidget(self.lbl_wifi_summary)

        self.dns_table = QTableWidget(0, 4)
        self.dns_table.setMinimumHeight(150)
        self.dns_table.setHorizontalHeaderLabels(["Proveedor DNS", "Primario", "Secundario", "Latencia (ms)"])
        configure_table_columns(self.dns_table, stretch_col=0)
        layout.addWidget(self.dns_table)
        return page

    def apply_translations(self) -> None:
        """Actualiza etiquetas principales de la pestaña Red al idioma activo."""
        self.lbl_adapter_prefix.setText(tr("net_adapter"))
        self.lbl_down_title.setText(tr("net_card_down"))
        self.lbl_up_title.setText(tr("net_card_up"))
        self.lbl_rping_title.setText(tr("net_card_rping"))
        self.lbl_iping_title.setText(tr("net_card_iping"))
        self.btn_detect_adapters.setText(tr("net_detect"))
        self.btn_refresh_net.setText(tr("net_analyze"))
        self.btn_speedtest.setText(tr("net_speedtest"))
        self.btn_open_router.setText(tr("net_open_router"))
        self.btn_config_router.setText(self._router_button_label())
        self.subtabs.setTabText(0, tr("net_sub_procs"))
        self.subtabs.setTabText(1, tr("net_sub_devices"))
        self.subtabs.setTabText(2, tr("net_sub_opt"))
        self.net_proc_table.setHorizontalHeaderLabels([tr("col_process"), "PID", tr("col_connections")])
        self.devices_table.setHorizontalHeaderLabels(
            [tr("col_alias"), "IP", "MAC", tr("col_vendor"), tr("col_status"), tr("col_action")]
        )
        self.dns_table.setHorizontalHeaderLabels(
            [tr("col_dns_provider"), tr("col_dns_primary"), tr("col_dns_secondary"), tr("col_latency")]
        )
        self.btn_scan_lan.setText(tr("net_scan_lan"))
        self.btn_scan_wifi_dns.setText(tr("net_scan_wifi_dns"))
        self.btn_dns_cf.setText(tr("net_dns_cf"))
        self.btn_gaming_nic.setText(tr("net_gaming_nic"))
        self.btn_flush_dns.setText(tr("net_flush_dns"))
        self.btn_restore.setText(tr("net_restore"))
        self.sparkline.set_labels(tr("net_live_label"), tr("net_peak_label"))
        self.lbl_devices_hint.setText(tr("net_devices_hint"))
        self.lbl_opt_hint.setText(tr("net_opt_hint"))
        if self.dns_table.rowCount() == 0:
            self.lbl_wifi_summary.setText(tr("net_wifi_idle"))
        if self._adapters_count > 0:
            self.lbl_adapters_count.setText(tr("net_adapters_count_fmt").format(count=self._adapters_count))
        else:
            self.lbl_adapters_count.setText(tr("net_adapters_detecting"))
        if self._last_net_snapshot is not None:
            self.apply_snapshot(self._last_net_snapshot)
        elif self.net_proc_table.rowCount() == 0:
            self.lbl_diagnosis.setText(tr("net_diag_idle"))
            self.lbl_adapter_meta.setText(
                tr("net_meta_fmt").format(name="--", speed="--", ip="--", gw="--", dns="--")
            )

    def _populate_adapters(self) -> None:
        # Carga instantánea por defecto para no bloquear el arranque; luego detecta en segundo plano
        self.adapter_combo.blockSignals(True)
        self.adapter_combo.clear()
        self.adapter_combo.addItem("Ethernet (detectando adaptadores...)", userData="Ethernet")
        self._adapter_name = "Ethernet"
        self.adapter_combo.blockSignals(False)
        self._adapter_init_timer = QTimer(self)
        self._adapter_init_timer.setSingleShot(True)
        self._adapter_init_timer.timeout.connect(self.load_adapters_async)
        self._adapter_init_timer.start(80)

    def load_adapters_async(self) -> None:
        self.btn_detect_adapters.setEnabled(False)
        self.lbl_adapters_count.setText("Detectando adaptadores...")
        worker = _AdaptersWorker()
        worker.finished_data.connect(self._apply_adapters_list)
        self._track_worker(worker)
        worker.start()

    def _apply_adapters_list(self, adapters: list[dict[str, str]], active_info: dict[str, object]) -> None:
        self.btn_detect_adapters.setEnabled(True)
        active_name = str(active_info.get("adapter_name") or "")
        self.adapter_combo.blockSignals(True)
        self.adapter_combo.clear()
        for ad in adapters:
            name = ad.get("name", "")
            desc = ad.get("description", "")
            label = f"{name} — {desc}" if desc else name
            self.adapter_combo.addItem(label, userData=name)
        if self.adapter_combo.count() == 0:
            self.adapter_combo.addItem(active_name or "Ethernet", userData=active_name or "Ethernet")
        idx = self.adapter_combo.findData(active_name)
        if idx >= 0:
            self.adapter_combo.setCurrentIndex(idx)
        self._adapter_name = str(self.adapter_combo.currentData() or active_name or "Ethernet")
        self.adapter_combo.blockSignals(False)
        count = len(adapters) if adapters else self.adapter_combo.count()
        self._adapters_count = count
        self.lbl_adapters_count.setText(tr("net_adapters_count_fmt").format(count=count))

    def apply_theme(self, palette) -> None:
        """Sincroniza la tira sparkline con los colores del tema activo."""
        self.sparkline.set_palette_colors(
            card_bg=palette.card,
            border=palette.border,
            accent=palette.accent,
            secondary=palette.title_accent,
            text=palette.text,
            muted=palette.text_muted,
        )

    def _sample_live_traffic(self) -> None:
        try:
            counters = psutil.net_io_counters()
            if counters is None:
                return
            now = time.monotonic()
            if self._last_io is None:
                self._last_io = (counters.bytes_recv, counters.bytes_sent, now)
                return
            prev_rx, prev_tx, prev_t = self._last_io
            dt = max(0.1, now - prev_t)
            down_mbps = max(0.0, (counters.bytes_recv - prev_rx) * 8.0 / (dt * 1_000_000.0))
            up_mbps = max(0.0, (counters.bytes_sent - prev_tx) * 8.0 / (dt * 1_000_000.0))
            self._last_io = (counters.bytes_recv, counters.bytes_sent, now)
            self.sparkline.push_sample(down_mbps, up_mbps)
        except Exception:
            pass

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._last_io = None
        self._sample_live_traffic()
        if not self._live_net_timer.isActive():
            self._live_net_timer.start()

    def hideEvent(self, event) -> None:  # type: ignore[override]
        super().hideEvent(event)
        self._live_net_timer.stop()

    def shutdown_workers(self) -> None:
        """Detiene temporizadores y espera brevemente a hilos activos antes de cerrar la app."""
        self._live_net_timer.stop()
        if hasattr(self, "_adapter_init_timer"):
            self._adapter_init_timer.stop()
        for worker in list(self._workers):
            if hasattr(worker, "isRunning") and worker.isRunning():  # type: ignore[attr-defined]
                worker.requestInterruption()  # type: ignore[attr-defined]
                worker.wait(500)  # type: ignore[attr-defined]

    def _on_adapter_changed(self) -> None:
        selected = str(self.adapter_combo.currentData() or "").strip()
        if selected:
            self._adapter_name = selected
            self.status_message.emit(f"Adaptador seleccionado: {selected}")

    def _track_worker(self, worker: object) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)  # type: ignore[attr-defined]

    def refresh_network(self) -> None:
        self.btn_refresh_net.setEnabled(False)
        self.btn_refresh_net.setText("Analizando...")
        self.network_loader.start(f"Analizando '{self._adapter_name}', latencia y procesos activos...")
        self.status_message.emit("Analizando red local y latencia...")
        worker = _NetworkSnapshotWorker(adapter_name=self._adapter_name)
        worker.finished_data.connect(self.apply_snapshot)
        worker.failed.connect(self._on_net_error)
        self._track_worker(worker)
        worker.start()

    def apply_snapshot(self, snap: NetworkSnapshot) -> None:
        self._last_net_snapshot = snap
        self.network_loader.stop()
        self.btn_refresh_net.setEnabled(True)
        self.btn_refresh_net.setText(tr("net_analyze"))
        self._gateway_ip = snap.gateway_ip or "192.168.1.1"
        self._adapter_name = snap.adapter_name or "Ethernet"

        self.lbl_down.setText(f"{snap.download_mbps:.2f} Mbps")
        self.lbl_up.setText(f"{snap.upload_mbps:.2f} Mbps")
        r_txt = f"{snap.router_ping.avg_ms} ms" if snap.router_ping.reachable else tr("net_no_reply")
        i_txt = f"{snap.internet_ping.avg_ms} ms" if snap.internet_ping.reachable else tr("net_no_reply")
        self.lbl_router_ping.setText(r_txt)
        self.lbl_inet_ping.setText(i_txt)
        self.lbl_diagnosis.setText(diagnose_bottleneck(snap.router_ping, snap.internet_ping))

        dns_str = ", ".join(snap.dns_servers[:2]) if snap.dns_servers else "Auto"
        self.lbl_adapter_meta.setText(
            tr("net_meta_fmt").format(
                name=snap.adapter_name,
                speed=snap.link_speed,
                ip=snap.local_ip,
                gw=self._gateway_ip,
                dns=dns_str,
            )
        )

        self.net_proc_table.setRowCount(len(snap.top_network_processes))
        for row, proc in enumerate(snap.top_network_processes):
            self.net_proc_table.setItem(row, 0, QTableWidgetItem(proc.name))
            self.net_proc_table.setItem(row, 1, QTableWidgetItem(str(proc.pid)))
            self.net_proc_table.setItem(row, 2, QTableWidgetItem(str(proc.connections)))

        self.status_message.emit(tr("net_status_updated"))

    def _on_net_error(self, err: str) -> None:
        self.network_loader.stop()
        self.btn_refresh_net.setEnabled(True)
        self.btn_refresh_net.setText("Analizar red")
        self.status_message.emit(f"Error de red: {err}")

    def run_speedtest_now(self) -> None:
        self.btn_speedtest.setEnabled(False)
        self.btn_speedtest.setText("Midiendo...")
        self.network_loader.start("Midiendo velocidad de bajada y subida (Cloudflare)...")
        self.status_message.emit("Ejecutando test de velocidad (Cloudflare)...")
        worker = _SpeedTestWorker()
        worker.finished_data.connect(self._on_speedtest_done)
        worker.failed.connect(self._on_speedtest_error)
        self._track_worker(worker)
        worker.start()

    def _on_speedtest_done(self, res: SpeedTestResult) -> None:
        self.network_loader.stop()
        self.btn_speedtest.setEnabled(True)
        self.btn_speedtest.setText("Medir velocidad")
        self.lbl_down.setText(f"{res.download_mbps} Mbps")
        self.lbl_up.setText(f"{res.upload_mbps} Mbps")
        self.lbl_diagnosis.setText(
            f"Speedtest ({res.provider}): Bajada {res.download_mbps} Mbps · "
            f"Subida {res.upload_mbps} Mbps · Latencia {res.latency_ms} ms."
        )
        self.status_message.emit("Test de velocidad completado.")

    def _on_speedtest_error(self, err: str) -> None:
        self.network_loader.stop()
        self.btn_speedtest.setEnabled(True)
        self.btn_speedtest.setText("Medir velocidad")
        self.status_message.emit(f"Error en speedtest: {err}")

    def _router_button_label(self) -> str:
        return tr("net_config_router_ok") if has_router_credentials() else tr("net_config_router")

    def open_router_config(self) -> None:
        dlg = RouterConfigDialog(gateway_ip=self._gateway_ip, parent=self)
        dlg.exec()
        self.btn_config_router.setText(self._router_button_label())

    def open_router_panel(self) -> None:
        webbrowser.open(f"http://{self._gateway_ip}")
        self.status_message.emit(f"Abriendo panel web del router en http://{self._gateway_ip}")

    def run_flush_dns(self) -> None:
        msg = flush_dns(self.policy)
        self.status_message.emit(msg)
        QMessageBox.information(self, tr("msg_net_dns_cache_title"), msg)

    def scan_devices_now(self) -> None:
        self.btn_scan_lan.setEnabled(False)
        self.btn_scan_lan.setText("Escaneando...")
        self.network_loader.start("Escaneando dispositivos conectados en tu red local...")
        self.status_message.emit("Escaneando dispositivos en tu red local...")
        worker = _DevicesWorker()
        worker.finished_data.connect(self.render_devices)
        worker.failed.connect(self._on_devices_error)
        self._track_worker(worker)
        worker.start()

    def render_devices(self, devices: list[LanDevice]) -> None:
        self.network_loader.stop()
        self.btn_scan_lan.setEnabled(True)
        self.btn_scan_lan.setText("Escanear red local")
        self._devices = devices
        self.devices_table.setRowCount(len(devices))
        new_count = 0
        for row, dev in enumerate(devices):
            self.devices_table.setRowHeight(row, 40)
            display_alias = dev.alias or dev.hostname or "(Sin alias)"
            self.devices_table.setItem(row, 0, QTableWidgetItem(display_alias))
            self.devices_table.setItem(row, 1, QTableWidgetItem(dev.ip))
            self.devices_table.setItem(row, 2, QTableWidgetItem(dev.mac))
            self.devices_table.setItem(row, 3, QTableWidgetItem(dev.vendor))

            if dev.is_gateway:
                state = "● Router"
            elif dev.is_this_pc:
                state = "● Este PC"
            elif dev.is_new:
                state = "★ Nuevo"
                new_count += 1
            else:
                state = "○ Conocido"
            self.devices_table.setItem(row, 4, QTableWidgetItem(state))

            action_box = QWidget()
            action_layout = QHBoxLayout(action_box)
            action_layout.setContentsMargins(2, 2, 2, 2)
            action_layout.setSpacing(6)

            btn_alias = QPushButton("Renombrar")
            btn_alias.setObjectName("secondaryBtn")
            btn_alias.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_alias.setAccessibleName(f"Renombrar dispositivo {display_alias}")
            btn_alias.clicked.connect(lambda _c=False, m=dev.mac, a=display_alias: self._rename_device(m, a))
            action_layout.addWidget(btn_alias)

            btn_block = QPushButton("Desbloquear" if dev.blocked else "Pausar")
            btn_block.setObjectName("enableBtn" if dev.blocked else "disableBtn")
            btn_block.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_block.setAccessibleName(
                f"{'Desbloquear' if dev.blocked else 'Pausar'} dispositivo {display_alias}"
            )
            btn_block.setEnabled(not dev.is_this_pc and not dev.is_gateway)
            target_block = not dev.blocked
            btn_block.clicked.connect(
                lambda _c=False, d=dev, blk=target_block: self._toggle_device_block(d, blk)
            )
            action_layout.addWidget(btn_block)

            self.devices_table.setCellWidget(row, 5, action_box)

        extra = f" ({new_count} nuevo(s))" if new_count else ""
        self.status_message.emit(f"LAN: {len(devices)} dispositivo(s) encontrado(s){extra}.")

    def _on_devices_error(self, err: str) -> None:
        self.network_loader.stop()
        self.btn_scan_lan.setEnabled(True)
        self.btn_scan_lan.setText("Escanear red local")
        self.status_message.emit(f"Error al escanear LAN: {err}")

    def _toggle_device_block(self, dev: LanDevice, block: bool) -> None:
        gateway_mac = next((d.mac for d in self._devices if d.is_gateway), None)
        own_mac = next((d.mac for d in self._devices if d.is_this_pc), None)
        plan = plan_toggle_device_block(
            mac=dev.mac,
            block=block,
            policy_engine=self.policy,
            own_mac=own_mac,
            gateway_mac=gateway_mac,
        )
        if plan.risk_level == RiskLevel.BLOCKED:
            QMessageBox.warning(self, tr("msg_net_blocked_title"), plan.summary)
            return

        ans = QMessageBox.question(
            self,
            tr("msg_net_dev_confirm_title"),
            tr("msg_net_dev_confirm_body").format(summary=plan.summary),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        adapter = build_configured_router_adapter()
        ok, msg = execute_toggle_device_block(plan, self.policy, adapter=adapter, approved=True)
        self.status_message.emit(msg)
        if ok:
            dev.blocked = block
            self.render_devices(self._devices)
            QMessageBox.information(self, tr("msg_net_dev_title"), msg)
        else:
            open_web = QMessageBox.question(
                self,
                tr("msg_net_open_router_title"),
                tr("msg_net_open_router_body").format(msg=msg),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if open_web == QMessageBox.StandardButton.Yes:
                self.open_router_panel()

    def _rename_device(self, mac: str, current_alias: str) -> None:
        new_name, ok = QInputDialog.getText(
            self,
            tr("msg_net_rename_title"),
            tr("msg_net_rename_prompt").format(mac=mac),
            text="" if current_alias == "(Sin alias)" else current_alias,
        )
        if ok and new_name.strip():
            save_device_alias(mac, new_name.strip())
            for dev in self._devices:
                if dev.mac == mac:
                    dev.alias = new_name.strip()
                    dev.is_new = False
            self.render_devices(self._devices)

    def scan_wifi_and_dns_now(self) -> None:
        self.btn_scan_wifi_dns.setEnabled(False)
        self.btn_scan_wifi_dns.setText("Analizando...")
        self.network_loader.start("Analizando canales Wi-Fi cercanos y latencia DNS...")
        self.status_message.emit("Analizando canales Wi-Fi y benchmark DNS...")
        worker = _WifiDnsWorker()
        worker.finished_data.connect(self.render_wifi_and_dns)
        worker.failed.connect(self._on_wifi_error)
        self._track_worker(worker)
        worker.start()

    def render_wifi_and_dns(self, wifi: WifiScanResult, dns_entries: list[DnsBenchmarkEntry]) -> None:
        self.network_loader.stop()
        self.btn_scan_wifi_dns.setEnabled(True)
        self.btn_scan_wifi_dns.setText("Analizar Wi-Fi y DNS")
        self.lbl_wifi_summary.setText(f"Wi-Fi: {wifi.message}")
        self.dns_table.setRowCount(len(dns_entries))
        for row, entry in enumerate(dns_entries):
            self.dns_table.setItem(row, 0, QTableWidgetItem(entry.name))
            self.dns_table.setItem(row, 1, QTableWidgetItem(entry.primary))
            self.dns_table.setItem(row, 2, QTableWidgetItem(entry.secondary))
            ms_str = f"{entry.latency_ms} ms" if entry.latency_ms is not None else "Sin respuesta"
            self.dns_table.setItem(row, 3, QTableWidgetItem(ms_str))
        self.status_message.emit("Análisis de Wi-Fi y DNS completado.")

    def _on_wifi_error(self, err: str) -> None:
        self.network_loader.stop()
        self.btn_scan_wifi_dns.setEnabled(True)
        self.btn_scan_wifi_dns.setText("Analizar Wi-Fi y DNS")
        self.status_message.emit(f"Error en análisis Wi-Fi/DNS: {err}")

    def apply_dns_change(self, primary: str, secondary: str) -> None:
        plan = plan_change_dns(primary, secondary, adapter_name=self._adapter_name)
        ans = QMessageBox.question(
            self,
            tr("msg_net_dns_confirm_title"),
            tr("msg_net_dns_confirm_body").format(
                summary=plan.summary,
                items="\n".join(plan.affected_items),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok = execute_change_dns(plan, self.policy, approved=True)
        if ok:
            msg = "DNS actualizado correctamente (backup guardado)."
        else:
            err = get_last_elevated_error()
            msg = f"Error al cambiar DNS: {err}" if err else tr("msg_uac_cancelled")
        self.status_message.emit(msg)
        QMessageBox.information(self, tr("msg_net_dns_title"), msg)

    def apply_nic_gaming_profile(self) -> None:
        plan = plan_nic_gaming_optimization(adapter_name=self._adapter_name)
        if plan.risk_level == RiskLevel.READ_ONLY:
            QMessageBox.information(self, tr("msg_net_nic_title"), plan.summary)
            return
        ans = QMessageBox.question(
            self,
            tr("msg_net_nic_confirm_title"),
            tr("msg_net_nic_confirm_body").format(
                summary=plan.summary,
                items="\n• ".join(plan.affected_items),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok = execute_nic_gaming_optimization(plan, self.policy, approved=True)
        if ok:
            msg = "Perfil Gaming aplicado y backup guardado."
        else:
            err = get_last_elevated_error()
            msg = (
                f"No se pudo persistir el perfil Gaming en '{self._adapter_name}': {err}"
                if err
                else tr("msg_uac_cancelled")
            )
        self.status_message.emit(msg)
        QMessageBox.information(self, tr("msg_net_nic_title"), msg)

    def restore_backup_now(self) -> None:
        plan = plan_restore_network_backup()
        if plan.risk_level == RiskLevel.READ_ONLY:
            QMessageBox.information(self, tr("msg_net_restore_title"), plan.summary)
            return
        ans = QMessageBox.question(
            self,
            tr("msg_net_restore_confirm_title"),
            tr("msg_net_restore_confirm_body").format(
                summary=plan.summary,
                items="\n• ".join(plan.affected_items),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok = execute_restore_network_backup(plan, self.policy, approved=True)
        if ok:
            msg = "Configuración previa de red restaurada."
        else:
            err = get_last_elevated_error()
            msg = f"Error al restaurar backup: {err}" if err else tr("msg_uac_cancelled")
        self.status_message.emit(msg)
        QMessageBox.information(self, tr("msg_net_restore_title"), msg)
