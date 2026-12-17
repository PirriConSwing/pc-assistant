"""Ventana de especificaciones del sistema y todo lo que PC Assistant ha rastreado."""

from __future__ import annotations

import platform
from typing import TYPE_CHECKING

import psutil
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.config import Settings, get_writable_data_dir
from pc_assistant.i18n import tr
from pc_assistant.monitor import collect_snapshot
from pc_assistant.network.credentials import has_router_credentials
from pc_assistant.network.monitor import (
    _run_powershell_json,
    get_active_adapter_info,
    list_network_adapters,
)
from pc_assistant.policy import PROTECTED_PROCESS_NAMES
from pc_assistant.ui.widgets import LoadingBanner

if TYPE_CHECKING:
    from pc_assistant.ui.main_window import MainWindow

THERMAL_KEYWORDS = ("throttlestop", "xtuservice", "msiafterburner", "rtss", "fancontrol")


def collect_system_specs(settings: Settings) -> dict[str, object]:
    """Recopila especificaciones reales del PC y el estado rastreado por la app."""
    cpu_name = platform.processor() or "CPU"
    gpus: list[str] = []

    raw_cpu = _run_powershell_json(
        "Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name | ConvertTo-Json -Compress",
        timeout=6,
    )
    if isinstance(raw_cpu, str) and raw_cpu.strip():
        cpu_name = raw_cpu.strip()

    raw_gpus = _run_powershell_json(
        "@(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) | ConvertTo-Json -Compress",
        timeout=6,
    )
    if isinstance(raw_gpus, list):
        gpus = [str(g).strip() for g in raw_gpus if str(g).strip()]
    elif isinstance(raw_gpus, str) and raw_gpus.strip():
        gpus = [raw_gpus.strip()]

    snap = collect_snapshot(settings=settings, top_n=1, cpu_interval=0.05)
    adapters = list_network_adapters()
    active_net = get_active_adapter_info()

    detected_thermal: list[str] = []
    for proc in psutil.process_iter(attrs=["name"]):
        try:
            pname = str(proc.info.get("name") or "")
            if any(k in pname.lower() for k in THERMAL_KEYWORDS) and pname not in detected_thermal:
                detected_thermal.append(pname)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return {
        "hostname": platform.node(),
        "os": platform.platform(),
        "arch": platform.machine(),
        "cpu_name": cpu_name,
        "cpu_physical": snap.cpu_cores_physical,
        "cpu_logical": snap.cpu_cores_logical,
        "ram_total_gb": snap.ram_total_gb,
        "gpus": gpus or ["Estándar / Integrada"],
        "disks": [
            f"{d.mountpoint} {d.used_gb}/{d.total_gb} GB ({d.free_gb} GB libres)"
            for d in snap.disks
        ],
        "adapters": [
            f"{a.get('name')} — {a.get('description')} ({a.get('link_speed')})"
            for a in adapters
        ],
        "active_ip": str(active_net.get("local_ip") or "--"),
        "gateway_ip": str(active_net.get("gateway_ip") or "--"),
        "dns_servers": [str(d) for d in (active_net.get("dns_servers") or [])],
        "thermal_tools": detected_thermal,
        "protected_count": len(PROTECTED_PROCESS_NAMES),
        "data_dir": str(get_writable_data_dir()),
        "ai_provider": settings.ai_provider,
        "ai_model": settings.ai_model,
        "app_language": settings.app_language,
        "app_theme": settings.app_theme,
        "router_saved": has_router_credentials(),
    }


def format_specs_markdown(specs: dict[str, object]) -> str:
    """Formatea un resumen Markdown listo para copiar al portapapeles."""
    disks = "\n".join(f"- {d}" for d in (specs.get("disks") or [])) or "- Ninguno"  # type: ignore[union-attr]
    adapters = "\n".join(f"- {a}" for a in (specs.get("adapters") or [])) or "- Ninguno"  # type: ignore[union-attr]
    thermal = ", ".join(specs.get("thermal_tools") or []) or "Ninguna activa"  # type: ignore[arg-type]
    gpus = ", ".join(specs.get("gpus") or [])  # type: ignore[arg-type]
    dns = ", ".join(specs.get("dns_servers") or []) or "Auto"  # type: ignore[arg-type]
    return (
        f"# Especificaciones y Rastreo — {specs.get('hostname', 'PC')}\n\n"
        "## Hardware\n"
        f"- **Sistema**: {specs.get('os')} ({specs.get('arch')})\n"
        f"- **CPU**: {specs.get('cpu_name')} ({specs.get('cpu_physical')}F / {specs.get('cpu_logical')}L)\n"
        f"- **GPU**: {gpus}\n"
        f"- **RAM Total**: {specs.get('ram_total_gb')} GB\n"
        f"{disks}\n\n"
        "## Red Rastreada\n"
        f"{adapters}\n"
        f"- **IP Local**: {specs.get('active_ip')} | **Router**: {specs.get('gateway_ip')} | **DNS**: {dns}\n\n"
        "## Estabilidad y Protección\n"
        f"- **Herramientas térmicas/undervolt activas**: {thermal}\n"
        f"- **Procesos críticos protegidos**: {specs.get('protected_count')}\n\n"
        "## Configuración de PC Assistant\n"
        f"- **Carpeta de datos**: {specs.get('data_dir')}\n"
        f"- **IA**: {specs.get('ai_provider')} ({specs.get('ai_model')})\n"
        f"- **Router guardado (Credential Manager)**: {'Sí' if specs.get('router_saved') else 'No'}\n"
    )


class _SpecsWorker(QThread):
    finished_specs = Signal(object)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings

    def run(self) -> None:
        self.finished_specs.emit(collect_system_specs(self._settings))


class SystemSpecsDialog(QDialog):
    """Ventana clara que muestra las especificaciones del sistema y todo lo rastreado."""

    def __init__(
        self,
        main_window: MainWindow,
        auto_load: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._main_window = main_window
        self._worker: _SpecsWorker | None = None
        self._last_specs: dict[str, object] = {}

        self.setWindowTitle(tr("specs_title"))
        self.resize(640, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        self.loader = LoadingBanner()
        root.addWidget(self.loader)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._content = QWidget()
        self._cards_layout = QVBoxLayout(self._content)
        self._cards_layout.setContentsMargins(4, 4, 4, 4)
        self._cards_layout.setSpacing(10)
        self._cards_layout.addStretch(1)
        scroll.setWidget(self._content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        self.btn_refresh = QPushButton(tr("btn_refresh"))
        self.btn_refresh.setObjectName("secondaryBtn")
        self.btn_refresh.clicked.connect(self.load_specs_async)

        self.btn_copy = QPushButton(tr("specs_btn_copy"))
        self.btn_copy.setObjectName("secondaryBtn")
        self.btn_copy.clicked.connect(self.copy_summary)

        btn_close = QPushButton(tr("btn_close"))
        btn_close.clicked.connect(self.accept)

        footer.addWidget(self.btn_refresh)
        footer.addWidget(self.btn_copy)
        footer.addStretch(1)
        footer.addWidget(btn_close)
        root.addLayout(footer)

        if auto_load:
            self.load_specs_async()

    def load_specs_async(self) -> None:
        self.btn_refresh.setEnabled(False)
        self.loader.start(tr("specs_loading"))
        self._worker = _SpecsWorker(self._main_window.settings)
        self._worker.finished_specs.connect(self.render_specs)
        self._worker.start()

    def _clear_cards(self) -> None:
        while self._cards_layout.count() > 1:
            item = self._cards_layout.takeAt(0)
            if item is not None and item.widget() is not None:
                item.widget().deleteLater()

    def _add_section_card(self, title: str, lines: list[str]) -> None:
        card = QFrame()
        card.setObjectName("assistantBubble")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("assistantSender")
        lbl_title.setStyleSheet("font-size: 13px; font-weight: 800; background: transparent;")
        layout.addWidget(lbl_title)

        body = QLabel("\n".join(lines))
        body.setObjectName("assistantBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        self._cards_layout.insertWidget(self._cards_layout.count() - 1, card)

    def render_specs(self, specs: dict[str, object]) -> None:
        self.loader.stop()
        self.btn_refresh.setEnabled(True)
        self._last_specs = specs
        self._clear_cards()

        gpus = ", ".join(specs.get("gpus") or [])  # type: ignore[arg-type]
        hw_lines = [
            tr("specs_host_fmt").format(host=specs.get("hostname"), os=specs.get("os"), arch=specs.get("arch")),
            tr("specs_cpu_fmt").format(cpu=specs.get("cpu_name"), phys=specs.get("cpu_physical"), log=specs.get("cpu_logical")),
            tr("specs_gpu_fmt").format(gpus=gpus),
            tr("specs_ram_fmt").format(ram=specs.get("ram_total_gb")),
        ]
        for d in specs.get("disks") or []:  # type: ignore[union-attr]
            hw_lines.append(tr("specs_disk_fmt").format(disk=d))
        self._add_section_card(tr("specs_card_hw"), hw_lines)

        dns = ", ".join(specs.get("dns_servers") or []) or tr("specs_auto")  # type: ignore[arg-type]
        net_lines = [tr("specs_adapter_fmt").format(adapter=ad) for ad in (specs.get("adapters") or [])] or [  # type: ignore[union-attr]
            tr("specs_no_adapters")
        ]
        net_lines.append(
            tr("specs_net_ip_fmt").format(ip=specs.get("active_ip"), gw=specs.get("gateway_ip"), dns=dns)
        )
        self._add_section_card(tr("specs_card_net"), net_lines)

        thermal = ", ".join(specs.get("thermal_tools") or []) or tr("specs_none_active")  # type: ignore[arg-type]
        sec_lines = [
            tr("specs_thermal_fmt").format(tools=thermal),
            tr("specs_protected_fmt").format(count=specs.get("protected_count")),
        ]
        self._add_section_card(tr("specs_card_sec"), sec_lines)

        cred_status = tr("specs_saved") if specs.get("router_saved") else tr("specs_not_configured")
        cfg_lines = [
            tr("specs_data_dir_fmt").format(path=specs.get("data_dir")),
            tr("specs_ai_fmt").format(prov=specs.get("ai_provider"), model=specs.get("ai_model")),
            tr("specs_lang_theme_fmt").format(lang=specs.get("app_language"), theme=specs.get("app_theme")),
            tr("specs_router_cred_fmt").format(status=cred_status),
        ]
        self._add_section_card(tr("specs_card_cfg"), cfg_lines)

    def copy_summary(self) -> None:
        if not self._last_specs:
            return
        QApplication.clipboard().setText(format_specs_markdown(self._last_specs))
        self.btn_copy.setText(tr("btn_copied"))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.wait(500)
        super().closeEvent(event)
