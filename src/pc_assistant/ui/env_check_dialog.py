"""Diálogo de comprobación del entorno y asistente de configuración en 1 clic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import psutil
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.i18n import tr
from pc_assistant.network.credentials import has_router_credentials

if TYPE_CHECKING:
    from pc_assistant.ui.main_window import MainWindow


@dataclass(slots=True)
class EnvironmentCheckItem:
    """Elemento individual de verificación del entorno del PC."""

    title: str
    status: str  # "ok" | "warning" | "optional"
    detail: str
    action_label: str = ""
    action_callback: Callable[[], None] | None = None


class EnvironmentCheckDialog(QDialog):
    """Ventana clara para verificar requisitos y resolver elementos faltantes en 1 clic."""

    def __init__(self, main_window: MainWindow, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._main_window = main_window
        self.setWindowTitle(tr("env_title"))
        self.resize(580, 500)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 16, 16, 16)
        self._root.setSpacing(12)

        self.summary_banner = QLabel()
        self.summary_banner.setWordWrap(True)
        self._root.addWidget(self.summary_banner)

        self._cards_container = QVBoxLayout()
        self._cards_container.setSpacing(8)
        self._root.addLayout(self._cards_container, 1)

        guide = QFrame()
        guide.setStyleSheet(
            "QFrame { background-color: #181128; border: 1px solid #352457; "
            "border-radius: 12px; padding: 8px 12px; }"
        )
        g_layout = QVBoxLayout(guide)
        g_layout.setContentsMargins(6, 4, 6, 4)
        g_layout.setSpacing(4)
        g_title = QLabel(tr("env_guide_title"))
        g_title.setStyleSheet("color: #ffd8b3; font-weight: 700; font-size: 12.5px; border: none; background: transparent;")
        g_body = QLabel(tr("env_guide_body"))
        g_body.setWordWrap(True)
        g_body.setStyleSheet("color: #d4c8f2; font-size: 12px; border: none; background: transparent;")
        g_layout.addWidget(g_title)
        g_layout.addWidget(g_body)
        self._root.addWidget(guide)

        footer = QHBoxLayout()
        btn_recheck = QPushButton(tr("env_btn_recheck"))
        btn_recheck.setObjectName("secondaryBtn")
        btn_recheck.clicked.connect(self.refresh_checks)

        btn_updates = QPushButton(tr("btn_check_updates"))
        btn_updates.setObjectName("secondaryBtn")
        btn_updates.clicked.connect(lambda: self._main_window.check_updates_async(manual=True))

        btn_continue = QPushButton(tr("btn_continue"))
        btn_continue.setObjectName("primaryBtn")
        btn_continue.clicked.connect(self.accept)

        footer.addWidget(btn_recheck)
        footer.addWidget(btn_updates)
        footer.addStretch(1)
        footer.addWidget(btn_continue)
        self._root.addLayout(footer)

        self.refresh_checks()

    def build_checks(self) -> list[EnvironmentCheckItem]:
        """Evalúa el estado real de hardware, red, IA, router y seguridad."""
        mw = self._main_window
        checks: list[EnvironmentCheckItem] = []

        # 1. Monitoreo de hardware
        try:
            cores = psutil.cpu_count(logical=True) or 1
            ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_hw_title"),
                    status="ok",
                    detail=tr("env_hw_ok").format(cores=cores, ram=ram_gb),
                )
            )
        except Exception as exc:  # pragma: no cover
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_hw_title"),
                    status="warning",
                    detail=tr("env_hw_err").format(err=exc),
                )
            )

        # 2. Adaptador de red activo
        adapter_name = getattr(mw.network_tab, "_adapter_name", "").strip()
        if adapter_name:
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_net_title"),
                    status="ok",
                    detail=tr("env_net_ok").format(name=adapter_name),
                    action_label=tr("env_net_btn_redetect"),
                    action_callback=self._redetect_adapters,
                )
            )
        else:
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_net_title"),
                    status="warning",
                    detail=tr("env_net_warn"),
                    action_label=tr("env_net_btn_detect"),
                    action_callback=self._redetect_adapters,
                )
            )

        # 3. Motor de IA
        if mw.chat_engine.is_ai_ready():
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_ai_title"),
                    status="ok",
                    detail=tr("env_ai_ok").format(prov=mw.settings.ai_provider.capitalize(), model=mw.settings.ai_model),
                    action_label=tr("env_ai_btn_change"),
                    action_callback=self._configure_ai,
                )
            )
        else:
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_ai_title"),
                    status="warning",
                    detail=tr("env_ai_warn"),
                    action_label=tr("env_ai_btn_setup"),
                    action_callback=self._configure_ai,
                )
            )

        # 4. Credenciales del router (opcional)
        if has_router_credentials():
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_rtr_title"),
                    status="ok",
                    detail=tr("env_rtr_ok"),
                    action_label=tr("env_rtr_btn_edit"),
                    action_callback=self._configure_router,
                )
            )
        else:
            checks.append(
                EnvironmentCheckItem(
                    title=tr("env_rtr_title"),
                    status="optional",
                    detail=tr("env_rtr_opt"),
                    action_label=tr("env_rtr_btn_setup"),
                    action_callback=self._configure_router,
                )
            )

        # 5. Política de seguridad y procesos protegidos
        checks.append(
            EnvironmentCheckItem(
                title=tr("env_sec_title"),
                status="ok",
                detail=tr("env_sec_detail"),
            )
        )
        return checks

    def _clear_cards(self) -> None:
        while self._cards_container.count():
            item = self._cards_container.takeAt(0)
            if item is not None and item.widget() is not None:
                item.widget().deleteLater()

    def refresh_checks(self) -> None:
        """Re-evalúa todos los requisitos y actualiza las tarjetas en pantalla."""
        self._clear_cards()
        checks = self.build_checks()
        has_warnings = any(c.status == "warning" for c in checks)

        if has_warnings:
            self.summary_banner.setText(tr("env_banner_warn"))
            self.summary_banner.setStyleSheet(
                "background-color: #3b1e36; color: #ffd8b3; border: 1px solid #ffb36b; "
                "border-radius: 12px; padding: 10px 14px; font-weight: 700;"
            )
        else:
            self.summary_banner.setText(tr("env_banner_ok"))
            self.summary_banner.setStyleSheet(
                "background-color: #1f2e29; color: #a7f3d0; border: 1px solid #2f5c43; "
                "border-radius: 12px; padding: 10px 14px; font-weight: 700;"
            )

        for chk in checks:
            card = QFrame()
            border = "#ffb36b" if chk.status == "warning" else "#362559"
            card.setStyleSheet(
                f"QFrame {{ background-color: #1d1430; border: 1px solid {border}; "
                "border-radius: 14px; padding: 8px 12px; }}"
            )
            row = QHBoxLayout(card)
            row.setContentsMargins(6, 4, 6, 4)
            row.setSpacing(10)

            badge_text = {"ok": "✓", "warning": "⚠", "optional": "○"}.get(chk.status, "•")
            badge_color = {"ok": "#a7f3d0", "warning": "#ffb36b", "optional": "#d4c8f2"}.get(
                chk.status, "#f3ecff"
            )
            lbl_icon = QLabel(badge_text)
            lbl_icon.setStyleSheet(
                f"color: {badge_color}; font-size: 16px; font-weight: 800; border: none; background: transparent;"
            )
            lbl_icon.setFixedWidth(24)

            text_col = QVBoxLayout()
            text_col.setSpacing(2)
            lbl_title = QLabel(chk.title)
            lbl_title.setStyleSheet(
                "color: #ffd8b3; font-size: 13px; font-weight: 700; border: none; background: transparent;"
            )
            lbl_detail = QLabel(chk.detail)
            lbl_detail.setWordWrap(True)
            lbl_detail.setStyleSheet(
                "color: #e6dcf7; font-size: 12px; border: none; background: transparent;"
            )
            text_col.addWidget(lbl_title)
            text_col.addWidget(lbl_detail)

            row.addWidget(lbl_icon)
            row.addLayout(text_col, 1)

            if chk.action_label and chk.action_callback is not None:
                btn = QPushButton(chk.action_label)
                if chk.status != "warning":
                    btn.setObjectName("secondaryBtn")
                btn.clicked.connect(chk.action_callback)
                row.addWidget(btn)

            self._cards_container.addWidget(card)

    def _redetect_adapters(self) -> None:
        self._main_window.network_tab.load_adapters_async()
        self.refresh_checks()

    def _configure_ai(self) -> None:
        self._main_window.open_ai_config_dialog()
        self.refresh_checks()

    def _configure_router(self) -> None:
        self._main_window.network_tab.open_router_config()
        self.refresh_checks()
