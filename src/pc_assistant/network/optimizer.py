"""Optimizaciones de red seguras y acciones con confirmación, UAC puntual y rollback."""

from __future__ import annotations

import base64
import ctypes
import json
import os
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from pc_assistant.config import get_writable_data_dir
from pc_assistant.network.monitor import CREATE_NO_WINDOW, _run_powershell_json, get_active_adapter_info
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel

DEFAULT_BACKUP_PATH = get_writable_data_dir() / "data" / "network_backup.json"

GAMING_NIC_KEYWORDS: dict[str, str] = {
    "EnableGreenEthernet": "Disabled",
    "PowerSavingMode": "Disabled",
    "*EEE": "Disabled",
    "AdvancedEEE": "Disabled",
}

NIC_PROPERTY_DESCRIPTIONS: dict[str, str] = {
    "EnableGreenEthernet": "Green Ethernet (reduce energía en el cable; puede añadir micro-latencia)",
    "PowerSavingMode": "Modo ahorro de energía de la tarjeta de red (puede causar picos de ping)",
    "*EEE": "Energy-Efficient Ethernet (ahorro de energía IEEE 802.3az)",
    "AdvancedEEE": "EEE Avanzado (ahorro agresivo de energía en reposo)",
}

DNS_PROVIDERS: list[tuple[str, str, str]] = [
    ("Cloudflare", "1.1.1.1", "1.0.0.1"),
    ("Google", "8.8.8.8", "8.8.4.4"),
    ("Quad9", "9.9.9.9", "149.112.112.112"),
]


@dataclass(slots=True)
class DnsBenchmarkEntry:
    """Resultado de latencia de un servidor DNS."""

    name: str
    primary: str
    secondary: str
    latency_ms: float | None


_LAST_ELEVATED_ERROR: str = ""


def get_last_elevated_error() -> str:
    """Devuelve el último mensaje de error capturado desde PowerShell elevado (si hubo)."""
    return _LAST_ELEVATED_ERROR


def is_user_admin() -> bool:
    """Comprueba si el proceso actual tiene privilegios de Administrador en Windows."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def _encode_powershell_command(script: str) -> str:
    """Codifica un script PowerShell en Base64 UTF-16LE para evitar errores de comillas."""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _run_elevated_powershell(commands: str, timeout: int = 30) -> bool:
    """Ejecuta un script PowerShell; si no somos admin, solicita elevación UAC puntual sin colisiones de comillas."""
    global _LAST_ELEVATED_ERROR
    err_file = Path(tempfile.gettempdir()) / f"pc_assistant_uac_err_{os.getpid()}.txt"
    err_file.unlink(missing_ok=True)
    err_ps = str(err_file).replace("'", "''")
    full_script = (
        "$ErrorActionPreference = 'Stop'; "
        f"try {{ {commands} }} catch {{ $_.Exception.Message | Out-File -FilePath '{err_ps}' -Encoding utf8; exit 1 }}"
    )
    encoded = _encode_powershell_command(full_script)

    try:
        if is_user_admin():
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            wrapper = (
                "$p = Start-Process powershell -Verb RunAs -PassThru -Wait -WindowStyle Hidden "
                f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}'; "
                "exit $p.ExitCode"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", wrapper],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )

        if proc.returncode == 0:
            _LAST_ELEVATED_ERROR = ""
            return True

        err_msg = ""
        if err_file.exists():
            try:
                err_msg = err_file.read_text(encoding="utf-8-sig", errors="replace").strip()
            except OSError:
                err_msg = ""
        _LAST_ELEVATED_ERROR = err_msg or (proc.stderr or "").strip()
        return False
    finally:
        err_file.unlink(missing_ok=True)


def flush_dns(policy_engine: PolicyEngine) -> str:
    """Vacía la caché DNS de Windows (acción segura SAFE_AUTO)."""
    plan = ActionPlan(
        action_type="flush_dns",
        risk_level=RiskLevel.SAFE_AUTO,
        summary="Vaciar caché DNS de Windows (ipconfig /flushdns)",
    )
    policy_engine.authorize(plan, approved=False)
    proc = subprocess.run(
        ["ipconfig", "/flushdns"],
        capture_output=True,
        text=True,
        timeout=10,
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode == 0:
        return "Caché DNS vaciada correctamente."
    return f"No se pudo vaciar la caché DNS: {proc.stderr.strip() or proc.stdout.strip()}"


def _probe_dns_tcp(ip: str, timeout: float = 1.5) -> float | None:
    """Mide latencia de conexión al puerto DNS 53 (rápido y sin privilegios)."""
    samples: list[float] = []
    for _ in range(2):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((ip, 53), timeout=timeout):
                samples.append((time.perf_counter() - t0) * 1000)
        except OSError:
            continue
    return round(sum(samples) / len(samples), 1) if samples else None


def benchmark_dns() -> list[DnsBenchmarkEntry]:
    """Compara la latencia hacia Cloudflare, Google y Quad9."""
    results: list[DnsBenchmarkEntry] = []
    for name, primary, secondary in DNS_PROVIDERS:
        ms = _probe_dns_tcp(primary)
        results.append(DnsBenchmarkEntry(name=name, primary=primary, secondary=secondary, latency_ms=ms))
    return sorted(results, key=lambda e: e.latency_ms if e.latency_ms is not None else 9999.0)


def read_nic_power_properties(adapter_name: str) -> dict[str, str]:
    """Lee los valores actuales de ahorro de energía de la tarjeta de red."""
    script = (
        f"$p = Get-NetAdapterAdvancedProperty -Name '{adapter_name}' -ErrorAction SilentlyContinue | "
        "Where-Object { $_.RegistryKeyword -in @('EnableGreenEthernet','PowerSavingMode','*EEE','AdvancedEEE') }; "
        "if (-not $p) { '[]' } else { @($p | Select-Object RegistryKeyword, DisplayValue) | ConvertTo-Json -Compress }"
    )
    data = _run_powershell_json(script, timeout=8)
    values: dict[str, str] = {}
    if isinstance(data, dict):
        data = [data]
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("RegistryKeyword"):
                values[str(item["RegistryKeyword"])] = str(item.get("DisplayValue") or "")
    return values


def _save_backup(backup_data: dict[str, object], backup_path: Path = DEFAULT_BACKUP_PATH) -> None:
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, object] = {}
    if backup_path.exists():
        try:
            existing = json.loads(backup_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
    existing.update(backup_data)
    backup_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")


def plan_change_dns(
    primary: str,
    secondary: str,
    adapter_name: str | None = None,
) -> ActionPlan:
    """Prepara un plan dry-run para cambiar los servidores DNS del adaptador activo."""
    info = get_active_adapter_info()
    target_adapter = adapter_name or str(info.get("adapter_name") or "Ethernet")
    current_dns = [str(d) for d in (info.get("dns_servers") or [])]

    return ActionPlan(
        action_type="change_dns",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=(
            f"Cambiar DNS de '{target_adapter}' a {primary}, {secondary} "
            "(requiere UAC; se guardará copia de seguridad reversible)"
        ),
        affected_items=[f"{target_adapter}: {current_dns} -> [{primary}, {secondary}]"],
        details={
            "adapter_name": target_adapter,
            "primary": primary,
            "secondary": secondary,
            "previous_dns": current_dns,
        },
    )


def execute_change_dns(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_BACKUP_PATH,
) -> bool:
    """Aplica el cambio de DNS tras confirmación guardando backup previo y pidiendo UAC si hace falta."""
    policy_engine.authorize(plan, approved=approved)
    adapter = str(plan.details["adapter_name"])
    primary = str(plan.details["primary"])
    secondary = str(plan.details["secondary"])

    _save_backup(
        {"dns": {"adapter_name": adapter, "previous_dns": plan.details.get("previous_dns", [])}},
        backup_path=backup_path,
    )
    cmd = f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ServerAddresses @('{primary}','{secondary}')"
    return _run_elevated_powershell(cmd)


def plan_nic_gaming_optimization(
    adapter_name: str | None = None,
    current_props: dict[str, str] | None = None,
) -> ActionPlan:
    """Prepara un plan dry-run para desactivar ahorro de energía en la tarjeta de red activa."""
    info = get_active_adapter_info()
    target_adapter = adapter_name or str(info.get("adapter_name") or "Ethernet")
    props = current_props if current_props is not None else read_nic_power_properties(target_adapter)

    changes: dict[str, tuple[str, str]] = {}
    for kw, desired in GAMING_NIC_KEYWORDS.items():
        if kw in props and props[kw].lower() != desired.lower():
            changes[kw] = (props[kw], desired)

    if not changes:
        return ActionPlan(
            action_type="optimize_nic_gaming",
            risk_level=RiskLevel.READ_ONLY,
            summary=f"La tarjeta '{target_adapter}' ya tiene desactivados los modos de ahorro de energía.",
            affected_items=[],
            details={"adapter_name": target_adapter, "changes": {}},
        )

    items = [
        f"{NIC_PROPERTY_DESCRIPTIONS.get(kw, kw)}: {old} -> {new}"
        for kw, (old, new) in changes.items()
    ]
    return ActionPlan(
        action_type="optimize_nic_gaming",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=(
            f"Optimizar '{target_adapter}' para gaming ({len(changes)} ajuste(s) de energía; "
            "requiere UAC y guarda backup reversible)"
        ),
        affected_items=items,
        details={"adapter_name": target_adapter, "changes": changes},
    )


def _display_to_registry_value(value: str) -> str:
    """Convierte valores de visualización (Disabled/Enabled, etc.) al valor numérico de registro."""
    norm = value.strip().lower()
    if norm in {"disabled", "deshabilitado", "desactivado", "off", "0"}:
        return "0"
    if norm in {"enabled", "habilitado", "activado", "on", "1"}:
        return "1"
    if norm.isdigit():
        return norm
    return value.strip()


def build_nic_property_commands(adapter: str, props: dict[str, str]) -> list[str]:
    """Genera comandos PowerShell con -RegistryValue y -NoRestart, y un único Restart-NetAdapter final."""
    cmds = [
        f"Set-NetAdapterAdvancedProperty -Name '{adapter}' -RegistryKeyword '{kw}' -RegistryValue '{_display_to_registry_value(val)}' -NoRestart"
        for kw, val in props.items()
    ]
    if cmds:
        cmds.append(f"Restart-NetAdapter -Name '{adapter}'")
    return cmds


def _is_nic_value_applied(actual: str, desired: str) -> bool:
    act = actual.strip().lower()
    des = desired.strip().lower()
    disabled_vals = {"disabled", "deshabilitado", "desactivado", "off", "0"}
    enabled_vals = {"enabled", "habilitado", "activado", "on", "1"}
    if des in disabled_vals:
        return act in disabled_vals
    if des in enabled_vals:
        return act in enabled_vals
    return act == des


def execute_nic_gaming_optimization(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_BACKUP_PATH,
) -> bool:
    """Aplica los ajustes gaming a la NIC tras confirmación y guarda snapshot de rollback."""
    policy_engine.authorize(plan, approved=approved)
    changes: dict[str, tuple[str, str]] = plan.details.get("changes", {})
    if not changes:
        return True

    adapter = str(plan.details["adapter_name"])
    previous_values = {kw: pair[0] for kw, pair in changes.items()}
    _save_backup(
        {"nic_gaming": {"adapter_name": adapter, "previous_props": previous_values}},
        backup_path=backup_path,
    )

    desired_props = {kw: pair[1] for kw, pair in changes.items()}
    cmds = build_nic_property_commands(adapter, desired_props)
    if not _run_elevated_powershell("; ".join(cmds)):
        return False

    # Esperamos brevemente tras Restart-NetAdapter y verificamos que los cambios hayan quedado persistidos
    time.sleep(0.5)
    updated = read_nic_power_properties(adapter)
    return all(_is_nic_value_applied(updated.get(kw, ""), pair[1]) for kw, pair in changes.items())


def plan_restore_network_backup(backup_path: Path = DEFAULT_BACKUP_PATH) -> ActionPlan:
    """Prepara la restauración de los ajustes previos de red/NIC desde el backup JSON."""
    if not backup_path.exists():
        return ActionPlan(
            action_type="restore_network_backup",
            risk_level=RiskLevel.READ_ONLY,
            summary="No existe ningún backup previo de red para restaurar.",
            affected_items=[],
            details={},
        )

    data = json.loads(backup_path.read_text(encoding="utf-8"))
    items: list[str] = []
    if "dns" in data:
        items.append(f"Restaurar DNS automático en {data['dns'].get('adapter_name')}")
    if "nic_gaming" in data:
        props = data["nic_gaming"].get("previous_props", {})
        items.append(f"Restaurar {len(props)} propiedad(es) NIC en {data['nic_gaming'].get('adapter_name')}")

    return ActionPlan(
        action_type="restore_network_backup",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary="Restaurar configuración previa de red y tarjeta NIC desde backup (requiere UAC)",
        affected_items=items,
        details={"backup": data},
    )


def execute_restore_network_backup(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> bool:
    """Restaura DNS a DHCP/previo y propiedades NIC desde el backup tras confirmación."""
    policy_engine.authorize(plan, approved=approved)
    data = plan.details.get("backup", {})
    cmds: list[str] = []

    if "dns" in data:
        adapter = str(data["dns"].get("adapter_name") or "Ethernet")
        cmds.append(f"Set-DnsClientServerAddress -InterfaceAlias '{adapter}' -ResetServerAddresses")
    if "nic_gaming" in data:
        adapter = str(data["nic_gaming"].get("adapter_name") or "Ethernet")
        prev_props = {
            str(kw): str(old_val)
            for kw, old_val in (data["nic_gaming"].get("previous_props") or {}).items()
        }
        cmds.extend(build_nic_property_commands(adapter, prev_props))

    if not cmds:
        return True
    return _run_elevated_powershell("; ".join(cmds))
