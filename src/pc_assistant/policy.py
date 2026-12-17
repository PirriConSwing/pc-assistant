"""Motor de políticas de seguridad y autonomía para acciones del sistema."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RiskLevel(str, Enum):
    """Nivel de riesgo y autonomía permitida para una acción."""

    READ_ONLY = "read_only"
    SAFE_AUTO = "safe_auto"
    REQUIRE_CONFIRMATION = "require_confirmation"
    BLOCKED = "blocked"


class PolicyError(Exception):
    """Error base del motor de políticas."""


class ConfirmationRequiredError(PolicyError):
    """Se lanza cuando una acción requiere confirmación explícita del usuario."""


class ActionBlockedError(PolicyError):
    """Se lanza cuando una acción está bloqueada por seguridad."""


PROTECTED_PROCESS_NAMES: frozenset[str] = frozenset(
    {
        "system",
        "system idle process",
        "registry",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "winlogon.exe",
        "services.exe",
        "lsass.exe",
        "svchost.exe",
        "explorer.exe",
        "dwm.exe",
        # Herramientas críticas de estabilidad térmica / undervolt
        "throttlestop.exe",
        "xtuservice.exe",
        "msiafterburner.exe",
        "rtss.exe",
        "fancontrol.exe",
    }
)

ACTION_RISK_MAP: dict[str, RiskLevel] = {
    "read_metrics": RiskLevel.READ_ONLY,
    "list_startup_apps": RiskLevel.READ_ONLY,
    "read_network": RiskLevel.READ_ONLY,
    "clean_safe_temp": RiskLevel.SAFE_AUTO,
    "flush_dns": RiskLevel.SAFE_AUTO,
    "kill_process": RiskLevel.REQUIRE_CONFIRMATION,
    "toggle_startup_app": RiskLevel.REQUIRE_CONFIRMATION,
    "organize_files": RiskLevel.REQUIRE_CONFIRMATION,
    "run_custom_script": RiskLevel.REQUIRE_CONFIRMATION,
    "change_dns": RiskLevel.REQUIRE_CONFIRMATION,
    "restart_adapter": RiskLevel.REQUIRE_CONFIRMATION,
    "optimize_nic_gaming": RiskLevel.REQUIRE_CONFIRMATION,
    "restore_network_backup": RiskLevel.REQUIRE_CONFIRMATION,
    "block_lan_device": RiskLevel.REQUIRE_CONFIRMATION,
    "run_integrity_check": RiskLevel.REQUIRE_CONFIRMATION,
    "toggle_windows_service": RiskLevel.REQUIRE_CONFIRMATION,
    "apply_system_tweak": RiskLevel.REQUIRE_CONFIRMATION,
    "apply_safe_optimization_profile": RiskLevel.REQUIRE_CONFIRMATION,
    "apply_optimization_preset": RiskLevel.REQUIRE_CONFIRMATION,
    "delete_storage_item": RiskLevel.REQUIRE_CONFIRMATION,
    "set_power_plan": RiskLevel.REQUIRE_CONFIRMATION,
    "restore_services_backup": RiskLevel.REQUIRE_CONFIRMATION,
}


@dataclass(slots=True)
class ActionPlan:
    """Representa una vista previa (dry-run) antes de ejecutar una acción."""

    action_type: str
    risk_level: RiskLevel
    summary: str
    affected_items: list[str] = field(default_factory=list)
    estimated_bytes_freed: int = 0
    details: dict[str, Any] = field(default_factory=dict)


class PolicyEngine:
    """Evalúa y aplica las reglas de autonomía (auto en seguras, confirmación en riesgo)."""

    def __init__(self, auto_execute_safe: bool = True) -> None:
        self.auto_execute_safe = auto_execute_safe

    def classify_action(self, action_type: str) -> RiskLevel:
        """Devuelve el nivel de riesgo de un tipo de acción (conservador por defecto)."""
        return ACTION_RISK_MAP.get(action_type, RiskLevel.REQUIRE_CONFIRMATION)

    def is_protected_process(self, process_name: str) -> bool:
        """Indica si un proceso crítico de Windows está protegido contra terminación."""
        return process_name.strip().lower() in PROTECTED_PROCESS_NAMES

    def authorize(self, plan: ActionPlan, approved: bool = False) -> None:
        """Valida si un plan puede ejecutarse según su nivel de riesgo y aprobación."""
        if plan.risk_level == RiskLevel.BLOCKED:
            raise ActionBlockedError(f"Acción bloqueada por seguridad: {plan.summary}")

        if plan.risk_level == RiskLevel.READ_ONLY:
            return

        if plan.risk_level == RiskLevel.SAFE_AUTO:
            if self.auto_execute_safe or approved:
                return
            raise ConfirmationRequiredError(
                f"La ejecución automática segura está desactivada; confirma antes de ejecutar: {plan.summary}"
            )

        if not approved:
            raise ConfirmationRequiredError(
                f"Esta acción requiere confirmación explícita tras revisar el dry-run: {plan.summary}"
            )
