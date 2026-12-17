"""Analizador de espacio en disco en Python puro con seguro anti-borrado."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import os
from pathlib import Path
import threading
import time

import psutil

from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel

PROTECTED_ROOT_DIRS: tuple[str, ...] = (
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "recovery",
    "boot",
    "efi",
    "$recycle.bin",
    "system volume information",
    "perflogs",
    "msocache",
    "intel",
    "amd",
    "nvidia",
    "drivers",
)

PROTECTED_FILE_NAMES: frozenset[str] = frozenset(
    {
        "pagefile.sys",
        "hiberfil.sys",
        "swapfile.sys",
        "bootmgr",
        "bootnxt",
        "ntuser.dat",
        "usrclass.dat",
        "desktop.ini",
        "boot.ini",
        "ntldr",
    }
)

THERMAL_TOOL_KEYWORDS: tuple[str, ...] = (
    "throttlestop",
    "xtu",
    "afterburner",
    "fancontrol",
    "rtss",
)


@dataclass(slots=True)
class DriveInfo:
    """Información de uso de una unidad o partición del sistema."""

    mountpoint: str
    label: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    percent: float


@dataclass(slots=True)
class StorageNode:
    """Nodo del árbol de almacenamiento con tamaño acumulado y estado de protección."""

    name: str
    path: str
    size_bytes: int
    is_dir: bool
    item_count: int
    protected: bool
    protected_reason: str
    children: list[StorageNode] = field(default_factory=list)


def format_bytes(size_bytes: int) -> str:
    """Formatea un tamaño en bytes a B, KB, MB, GB o TB."""
    val = float(max(0, size_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{val:.2f} TB"


def list_drives() -> list[DriveInfo]:
    """Lista las unidades montadas accesibles usando psutil."""
    drives: list[DriveInfo] = []
    seen: set[str] = set()
    for part in psutil.disk_partitions(all=False):
        mp = part.mountpoint
        if not mp or mp in seen:
            continue
        if "cdrom" in (part.opts or "").lower():
            continue
        try:
            usage = psutil.disk_usage(mp)
        except (PermissionError, OSError):
            continue
        seen.add(mp)
        drives.append(
            DriveInfo(
                mountpoint=mp,
                label=part.device or mp,
                total_bytes=int(usage.total),
                used_bytes=int(usage.used),
                free_bytes=int(usage.free),
                percent=float(usage.percent),
            )
        )
    return drives


def is_protected_storage_path(path: str | Path) -> tuple[bool, str]:
    """Evalúa si una ruta está protegida contra borrado para no comprometer el sistema."""
    raw = str(path).strip()
    if not raw:
        return True, "Ruta vacía"

    norm = os.path.normcase(os.path.abspath(raw))
    p = Path(norm)

    # Raíz de disco (ej. C:\)
    if p.parent == p:
        return True, "Raíz de unidad del sistema"

    name_lower = p.name.lower()
    if name_lower in PROTECTED_FILE_NAMES:
        return True, f"Archivo crítico de Windows ({p.name})"

    if any(kw in norm for kw in THERMAL_TOOL_KEYWORDS):
        return True, "Herramienta de estabilidad térmica / undervolt protegida"

    drive, rest = os.path.splitdrive(norm)
    parts = [seg for seg in rest.strip("\\/").split(os.sep) if seg]
    if not parts:
        return True, "Raíz de unidad del sistema"

    first = parts[0].lower()
    if first in PROTECTED_ROOT_DIRS:
        return True, f"Carpeta crítica del sistema ({parts[0]})"

    if first == "users":
        # Bloquea \Users, \Users\<user>, \Users\<user>\AppData, Local, Roaming, LocalLow y Microsoft dentro de AppData
        if len(parts) <= 2:
            return True, "Carpeta principal de perfil de usuario"
        if len(parts) == 3 and parts[2].lower() == "appdata":
            return True, "Carpeta AppData protegida"
        if len(parts) == 4 and parts[2].lower() == "appdata" and parts[3].lower() in {"local", "roaming", "locallow"}:
            return True, f"Carpeta AppData\\{parts[3]} protegida"
        if (
            len(parts) >= 5
            and parts[2].lower() == "appdata"
            and parts[3].lower() in {"local", "roaming"}
            and parts[4].lower() == "microsoft"
        ):
            return True, "Datos internos de Microsoft/Windows protegidos"

    # Evitar también rutas de Windows en sistemas no estándar
    if not drive and first in PROTECTED_ROOT_DIRS:
        return True, "Ruta del sistema protegida"

    return False, ""


def scan_directory_tree(
    root_path: str | Path,
    max_depth: int = 3,
    max_children_per_node: int = 60,
    cancel_event: threading.Event | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> StorageNode:
    """Escanea recursivamente una ruta con os.scandir sumando tamaños reales y podando la vista."""
    root_str = os.path.abspath(str(root_path))
    items_seen = 0
    bytes_seen = 0
    last_emit = time.monotonic()

    def _walk(path_str: str, display_name: str, depth: int) -> StorageNode:
        nonlocal items_seen, bytes_seen, last_emit
        protected, reason = is_protected_storage_path(path_str)

        if cancel_event is not None and cancel_event.is_set():
            return StorageNode(
                name=display_name,
                path=path_str,
                size_bytes=0,
                is_dir=True,
                item_count=0,
                protected=protected,
                protected_reason=reason,
            )

        total_size = 0
        total_items = 0
        collected_children: list[StorageNode] = []

        try:
            with os.scandir(path_str) as it:
                for entry in it:
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    try:
                        if entry.is_symlink() or (hasattr(entry, "is_junction") and entry.is_junction()):
                            continue
                        is_dir = entry.is_dir(follow_symlinks=False)
                        if is_dir:
                            child = _walk(entry.path, entry.name, depth + 1)
                            total_size += child.size_bytes
                            total_items += 1 + child.item_count
                            if depth < max_depth:
                                collected_children.append(child)
                        else:
                            fsize = entry.stat(follow_symlinks=False).st_size
                            total_size += fsize
                            total_items += 1
                            items_seen += 1
                            bytes_seen += fsize
                            if progress_cb is not None:
                                now = time.monotonic()
                                if items_seen == 1 or items_seen % 200 == 0 or (now - last_emit) >= 0.25:
                                    last_emit = now
                                    progress_cb(items_seen, bytes_seen)
                            if depth < max_depth:
                                c_prot, c_reason = is_protected_storage_path(entry.path)
                                collected_children.append(
                                    StorageNode(
                                        name=entry.name,
                                        path=entry.path,
                                        size_bytes=fsize,
                                        is_dir=False,
                                        item_count=1,
                                        protected=c_prot,
                                        protected_reason=c_reason,
                                    )
                                )
                    except (PermissionError, OSError):
                        continue
        except (PermissionError, OSError):
            pass

        if depth < max_depth and len(collected_children) > 1:
            collected_children.sort(key=lambda n: n.size_bytes, reverse=True)
            if len(collected_children) > max_children_per_node:
                collected_children = collected_children[:max_children_per_node]

        return StorageNode(
            name=display_name,
            path=path_str,
            size_bytes=total_size,
            is_dir=True,
            item_count=total_items,
            protected=protected,
            protected_reason=reason,
            children=collected_children,
        )

    root_name = Path(root_str).name or root_str
    return _walk(root_str, root_name, 0)


def plan_delete_storage_item(target_path: str | Path, size_bytes: int = 0) -> ActionPlan:
    """Prepara el envío seguro a la Papelera de Reciclaje con bloqueo estricto de rutas críticas."""
    abs_path = os.path.abspath(str(target_path))
    protected, reason = is_protected_storage_path(abs_path)
    if protected:
        return ActionPlan(
            action_type="delete_storage_item",
            risk_level=RiskLevel.BLOCKED,
            summary=f"Bloqueado por seguridad: {reason} ({abs_path}).",
            affected_items=[abs_path],
            details={"path": abs_path, "reason": reason},
        )

    size_txt = f" ({format_bytes(size_bytes)})" if size_bytes > 0 else ""
    return ActionPlan(
        action_type="delete_storage_item",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"Enviar a la Papelera de Reciclaje{size_txt}: {abs_path}",
        affected_items=[abs_path],
        estimated_bytes_freed=max(0, int(size_bytes)),
        details={"path": abs_path},
    )


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", wintypes.LPVOID),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def _send_to_recycle_bin(target_path: str) -> bool:
    """Envía un archivo o carpeta a la Papelera de Reciclaje usando shell32.SHFileOperationW."""
    fo_delete = 0x0003
    fof_silent = 0x0004
    fof_noconfirmation = 0x0010
    fof_allowundo = 0x0040

    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = fo_delete
    op.pFrom = f"{target_path}\0\0"
    op.pTo = None
    op.fFlags = fof_allowundo | fof_noconfirmation | fof_silent
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None

    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))  # type: ignore[attr-defined]
    return res == 0 and not bool(op.fAnyOperationsAborted)


def execute_delete_storage_item(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> bool:
    """Ejecuta el envío a la Papelera tras autorización de PolicyEngine y doble chequeo de protección."""
    policy_engine.authorize(plan, approved=approved)
    target = str(plan.details.get("path") or "")
    protected, _reason = is_protected_storage_path(target)
    if protected or not target or not os.path.exists(target):
        return False
    return _send_to_recycle_bin(target)
