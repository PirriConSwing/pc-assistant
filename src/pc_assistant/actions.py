"""Acciones del sistema con impacto: siempre requieren dry-run y confirmación."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel

FILE_CATEGORIES: dict[str, set[str]] = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".msix"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a"},
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
    "Code": {".py", ".js", ".ts", ".json", ".yaml", ".yml", ".html", ".css", ".ps1", ".bat"},
}


@dataclass(slots=True)
class StartupApp:
    """Aplicación configurada para iniciarse con Windows."""

    name: str
    command: str
    source: str
    enabled: bool = True


@dataclass(slots=True)
class OrganizeResult:
    """Resultado de organizar archivos en un directorio."""

    moved: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _read_startup_approved_map() -> dict[str, bool]:
    """Lee el estado habilitado/deshabilitado nativo de Windows (StartupApproved\\Run)."""
    states: dict[str, bool] = {}
    if sys.platform != "win32":
        return states

    import winreg  # type: ignore[import-not-found]

    approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, approved_path) as key:
            index = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, index)
                    if isinstance(value, (bytes, bytearray)) and len(value) >= 1:
                        # En Windows, el primer byte 0x02 o 0x06 indica habilitado; 0x03 indica deshabilitado
                        states[str(name)] = value[0] in (0x02, 0x06)
                    index += 1
                except OSError:
                    break
    except OSError:
        pass
    return states


def list_startup_apps() -> list[StartupApp]:
    """Lista los programas de inicio del usuario actual en Windows con su estado activo/inactivo."""
    apps: list[StartupApp] = []
    if sys.platform != "win32":
        return apps

    import winreg  # type: ignore[import-not-found]

    approved_map = _read_startup_approved_map()
    reg_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            index = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, index)
                    app_name = str(name)
                    apps.append(
                        StartupApp(
                            name=app_name,
                            command=str(value),
                            source="HKCU\\Run",
                            enabled=approved_map.get(app_name, True),
                        )
                    )
                    index += 1
                except OSError:
                    break
    except OSError:
        pass

    return sorted(apps, key=lambda a: a.name.lower())


def plan_toggle_startup_app(
    app_name: str,
    enable: bool,
    policy_engine: PolicyEngine,
) -> ActionPlan:
    """Prepara un plan dry-run para activar o desactivar una app al inicio de Windows."""
    if not enable and policy_engine.is_protected_process(f"{app_name}.exe"):
        return ActionPlan(
            action_type="toggle_startup_app",
            risk_level=RiskLevel.BLOCKED,
            summary=f"Aplicación protegida del sistema/undervolt: {app_name}",
            affected_items=[app_name],
            details={"name": app_name, "enable": enable},
        )

    verb = "Activar" if enable else "Desactivar"
    return ActionPlan(
        action_type="toggle_startup_app",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"{verb} '{app_name}' en el inicio de Windows (reversible, igual que el Administrador de tareas)",
        affected_items=[f"{app_name} -> {'Activa' if enable else 'Desactivada'}"],
        details={"name": app_name, "enable": enable},
    )


def execute_toggle_startup_app(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> bool:
    """Activa o desactiva una app en HKCU\\Explorer\\StartupApproved\\Run tras confirmación."""
    policy_engine.authorize(plan, approved=approved)
    if sys.platform != "win32":
        return False

    import winreg  # type: ignore[import-not-found]

    app_name = str(plan.details["name"])
    enable = bool(plan.details["enable"])
    approved_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

    # Formato binario estándar de 12 bytes que usa el Administrador de tareas de Windows
    payload = bytes([0x02] + [0x00] * 11) if enable else bytes([0x03] + [0x00] * 11)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, approved_path) as key:
        winreg.SetValueEx(key, app_name, 0, winreg.REG_BINARY, payload)
    return True


def plan_kill_process(pid: int, policy_engine: PolicyEngine) -> ActionPlan:
    """Genera un plan dry-run para finalizar un proceso, bloqueando procesos críticos."""
    proc = psutil.Process(pid)
    name = proc.name()
    mem_mb = round(proc.memory_info().rss / (1024**2), 1)

    if policy_engine.is_protected_process(name):
        return ActionPlan(
            action_type="kill_process",
            risk_level=RiskLevel.BLOCKED,
            summary=f"Proceso crítico del sistema protegido: {name} (PID {pid})",
            affected_items=[f"{name} (PID {pid})"],
            details={"pid": pid, "name": name, "memory_mb": mem_mb},
        )

    return ActionPlan(
        action_type="kill_process",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"Finalizar proceso {name} (PID {pid}, {mem_mb} MB RAM)",
        affected_items=[f"{name} (PID {pid})"],
        details={"pid": pid, "name": name, "memory_mb": mem_mb},
    )


def execute_kill_process(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> bool:
    """Finaliza un proceso solo si la política y el usuario lo aprueban."""
    policy_engine.authorize(plan, approved=approved)
    pid = int(plan.details["pid"])
    proc = psutil.Process(pid)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except psutil.TimeoutExpired:
        proc.kill()
    return True


def _categorize_extension(ext: str) -> str:
    lower = ext.lower()
    for category, extensions in FILE_CATEGORIES.items():
        if lower in extensions:
            return category
    return "Other"


def plan_organize_folder(directory: Path) -> ActionPlan:
    """Prepara un plan dry-run para ordenar archivos sueltos en subcarpetas por tipo."""
    root = directory.resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Directorio no válido: {root}")

    moves: list[tuple[str, str]] = []
    for entry in sorted(root.iterdir()):
        if not entry.is_file() or entry.name.startswith("."):
            continue
        category = _categorize_extension(entry.suffix)
        dest = root / category / entry.name
        moves.append((str(entry), str(dest)))

    return ActionPlan(
        action_type="organize_files",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"Organizar {len(moves)} archivo(s) en {root} por categoría",
        affected_items=[f"{Path(src).name} -> {Path(dst).parent.name}/" for src, dst in moves],
        details={"root": str(root), "moves": moves},
    )


def _unique_destination(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    counter = 1
    while True:
        candidate = dest.with_name(f"{stem}_{counter}{suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def execute_organize_folder(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> OrganizeResult:
    """Mueve los archivos planificados solo tras aprobación explícita."""
    policy_engine.authorize(plan, approved=approved)
    result = OrganizeResult()

    for src_str, dst_str in plan.details.get("moves", []):
        src = Path(src_str)
        dst = Path(dst_str)
        if not src.exists():
            result.skipped.append(src_str)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        final_dst = _unique_destination(dst)
        shutil.move(str(src), str(final_dst))
        result.moved.append((str(src), str(final_dst)))

    return result
