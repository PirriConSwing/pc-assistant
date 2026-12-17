"""Analizador de espacio en disco en Python puro con seguro anti-borrado."""

from __future__ import annotations

from collections.abc import Callable
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import psutil

from pc_assistant.i18n import get_language
from pc_assistant.network.monitor import CREATE_NO_WINDOW
from pc_assistant.network.optimizer import _encode_powershell_command, is_user_admin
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


@dataclass(slots=True)
class DiskHealthInfo:
    """Salud física y contadores SMART/NVMe vinculados a un disco físico."""

    device_id: str
    friendly_name: str
    media_type: str
    bus_type: str
    health_status: str
    operational_status: str
    size_bytes: int
    temperature_c: int | None = None
    wear_percent: int | None = None
    power_on_hours: int | None = None
    read_errors: int | None = None
    write_errors: int | None = None


def _opt_int(val: object) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def parse_disk_health_payload(payload: dict[str, object]) -> dict[str, DiskHealthInfo]:
    """Mapea cada letra de unidad ('C', 'F', ...) a su disco físico real."""
    raw_disks = payload.get("disks") or []
    raw_parts = payload.get("partitions") or []
    if isinstance(raw_disks, dict):
        raw_disks = [raw_disks]
    if isinstance(raw_parts, dict):
        raw_parts = [raw_parts]

    disks_by_id: dict[str, DiskHealthInfo] = {}
    for d in raw_disks:
        if not isinstance(d, dict):
            continue
        dev_id = str(d.get("DeviceId") if d.get("DeviceId") is not None else "").strip()
        if not dev_id:
            continue
        disks_by_id[dev_id] = DiskHealthInfo(
            device_id=dev_id,
            friendly_name=str(d.get("FriendlyName") or "Disk").strip(),
            media_type=str(d.get("MediaType") or "").strip(),
            bus_type=str(d.get("BusType") or "").strip(),
            health_status=str(d.get("HealthStatus") or "Unknown").strip(),
            operational_status=str(d.get("OperationalStatus") or "OK").strip(),
            size_bytes=_opt_int(d.get("Size")) or 0,
        )

    result: dict[str, DiskHealthInfo] = {}
    for p in raw_parts:
        if not isinstance(p, dict):
            continue
        letter = str(p.get("DriveLetter") or "").strip().rstrip(":\\/").upper()
        disk_num = str(p.get("DiskNumber") if p.get("DiskNumber") is not None else "").strip()
        if letter and disk_num in disks_by_id:
            src = disks_by_id[disk_num]
            result[letter] = DiskHealthInfo(
                device_id=src.device_id,
                friendly_name=src.friendly_name,
                media_type=src.media_type,
                bus_type=src.bus_type,
                health_status=src.health_status,
                operational_status=src.operational_status,
                size_bytes=src.size_bytes,
            )
    return result


def read_disks_health() -> dict[str, DiskHealthInfo]:
    """Lee la salud básica y tipo de cada disco físico en Windows sin UAC."""
    ps_cmd = (
        "$parts = Get-Partition | Where-Object { $_.DriveLetter } | "
        "Select-Object @{N='DriveLetter';E={[string]$_.DriveLetter}}, DiskNumber; "
        "$disks = Get-PhysicalDisk | Select-Object DeviceId, FriendlyName, MediaType, BusType, HealthStatus, OperationalStatus, Size; "
        "@{ partitions = @($parts); disks = @($disks) } | ConvertTo-Json -Depth 4"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=CREATE_NO_WINDOW,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        payload = json.loads(proc.stdout)
        return parse_disk_health_payload(payload) if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _parse_smart_counters(raw: object) -> dict[str, dict[str, int | None]]:
    items = [raw] if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out: dict[str, dict[str, int | None]] = {}
    for entry in items:
        if not isinstance(entry, dict):
            continue
        dev_id = str(entry.get("DeviceId") if entry.get("DeviceId") is not None else "").strip()
        if not dev_id:
            continue
        out[dev_id] = {
            "temperature_c": _opt_int(entry.get("Temperature")),
            "wear_percent": _opt_int(entry.get("Wear")),
            "power_on_hours": _opt_int(entry.get("PowerOnHours")),
            "read_errors": _opt_int(entry.get("ReadErrorsTotal")),
            "write_errors": _opt_int(entry.get("WriteErrorsTotal")),
        }
    return out


def read_smart_reliability_elevated() -> dict[str, dict[str, int | None]]:
    """Lee contadores SMART (desgaste, temperatura, horas, errores) con UAC puntual."""
    if is_user_admin():
        ps_cmd = (
            "Get-PhysicalDisk | Get-StorageReliabilityCounter | "
            "Select-Object DeviceId, Temperature, Wear, PowerOnHours, ReadErrorsTotal, WriteErrorsTotal | "
            "ConvertTo-Json -Depth 3"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=12,
                creationflags=CREATE_NO_WINDOW,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return {}
            return _parse_smart_counters(json.loads(proc.stdout))
        except Exception:
            return {}

    out_file = Path(tempfile.gettempdir()) / f"pc_assistant_smart_{os.getpid()}.json"
    out_file.unlink(missing_ok=True)
    out_ps = str(out_file).replace("'", "''")
    elevated_cmd = (
        "$ErrorActionPreference = 'Stop'; "
        "$data = @(Get-PhysicalDisk | Get-StorageReliabilityCounter | "
        "Select-Object DeviceId, Temperature, Wear, PowerOnHours, ReadErrorsTotal, WriteErrorsTotal); "
        f"$data | ConvertTo-Json -Depth 3 | Out-File -FilePath '{out_ps}' -Encoding utf8"
    )
    encoded_inner = _encode_powershell_command(elevated_cmd)
    wrapper = (
        "$p = Start-Process powershell -Verb RunAs -PassThru -Wait -WindowStyle Hidden "
        f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded_inner}'; "
        "exit $p.ExitCode"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", _encode_powershell_command(wrapper)],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=CREATE_NO_WINDOW,
        )
        if proc.returncode != 0 or not out_file.exists():
            return {}
        raw_text = out_file.read_text(encoding="utf-8-sig").strip()
        if not raw_text:
            return {}
        return _parse_smart_counters(json.loads(raw_text))
    except Exception:
        return {}
    finally:
        out_file.unlink(missing_ok=True)


def merge_smart_into_health(
    health_map: dict[str, DiskHealthInfo],
    smart_map: dict[str, dict[str, int | None]],
) -> None:
    """Inyecta contadores SMART leídos por DeviceId en los discos mapeados por letra."""
    for info in health_map.values():
        counters = smart_map.get(info.device_id)
        if not counters:
            continue
        info.temperature_c = counters.get("temperature_c")
        info.wear_percent = counters.get("wear_percent")
        info.power_on_hours = counters.get("power_on_hours")
        info.read_errors = counters.get("read_errors")
        info.write_errors = counters.get("write_errors")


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


def storage_node_to_dict(node: StorageNode) -> dict[str, object]:
    """Serializa un StorageNode a un diccionario JSON ligero."""
    return {
        "name": node.name,
        "path": node.path,
        "size_bytes": int(node.size_bytes),
        "is_dir": bool(node.is_dir),
        "item_count": int(node.item_count),
        "protected": bool(node.protected),
        "protected_reason": node.protected_reason,
        "children": [storage_node_to_dict(c) for c in node.children],
    }


def storage_node_from_dict(data: dict[str, object]) -> StorageNode:
    """Reconstruye un StorageNode desde un diccionario JSON."""
    raw_children = data.get("children") or []
    children = [
        storage_node_from_dict(item)
        for item in raw_children
        if isinstance(item, dict)
    ]
    return StorageNode(
        name=str(data.get("name") or ""),
        path=str(data.get("path") or ""),
        size_bytes=int(data.get("size_bytes") or 0),
        is_dir=bool(data.get("is_dir", True)),
        item_count=int(data.get("item_count") or 0),
        protected=bool(data.get("protected", False)),
        protected_reason=str(data.get("protected_reason") or ""),
        children=children,
    )


def run_elevated_storage_scan(
    target_path: str | Path,
    cancel_event: threading.Event | None = None,
) -> StorageNode | None:
    """Ejecuta un escaneo completo con UAC puntual usando un subproceso Python aislado."""
    abs_target = os.path.abspath(str(target_path))
    if is_user_admin():
        return scan_directory_tree(abs_target, cancel_event=cancel_event)

    out_file = Path(tempfile.gettempdir()) / f"pc_assistant_storage_{os.getpid()}.json"
    out_file.unlink(missing_ok=True)

    if getattr(sys, "frozen", False):
        arg_list = ["--scan-storage", abs_target, "--out", str(out_file)]
    else:
        arg_list = ["-m", "pc_assistant.ui.app", "--scan-storage", abs_target, "--out", str(out_file)]

    ps_args = ",".join("'" + a.replace("'", "''") + "'" for a in arg_list)
    exe_ps = sys.executable.replace("'", "''")
    ps_script = (
        f"$p = Start-Process -FilePath '{exe_ps}' -Verb RunAs -PassThru -WindowStyle Hidden "
        f"-ArgumentList @({ps_args}); "
        "if ($null -eq $p) { exit 1 }; $p.WaitForExit(); exit $p.ExitCode"
    )
    encoded = _encode_powershell_command(ps_script)

    proc: subprocess.Popen[str] | None = None
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=CREATE_NO_WINDOW,
        )
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                return None
            time.sleep(0.2)

        if proc.returncode != 0 or not out_file.exists():
            return None
        payload = json.loads(out_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return None
        return storage_node_from_dict(payload)
    except Exception:
        return None
    finally:
        out_file.unlink(missing_ok=True)


_STORAGE_EXPLANATIONS: dict[str, dict[str, str]] = {
    "es": {
        "winsxs": "Almacén de componentes de Windows (actualizaciones y copias de seguridad del sistema). Es normal que ocupe varios GB; no lo borres manualmente (usa DISM/Liberador).",
        "softwaredistribution": "Caché de descargas de Windows Update. Es normal que crezca tras actualizar; no la borres a mano mientras Windows Update esté activo.",
        "system volume information": "Puntos de restauración y metadatos internos de NTFS. Protegida por el sistema; no conviene tocarla manualmente.",
        "hiberfil.sys": "Archivo de hibernación e inicio rápido de Windows (ocupa parte de tu RAM). Protegido por el sistema.",
        "pagefile.sys": "Archivo de paginación (memoria virtual de Windows en disco). Protegido y necesario para estabilidad.",
        "swapfile.sys": "Archivo de intercambio ligero usado por aplicaciones modernas de Windows. Protegido por el sistema.",
        "installer": "Paquetes de instalación y desinstalación (.msi/.msp) de programas. No conviene borrarlo o fallarán desinstalaciones.",
        "driverstore": "Repositorio oficial de controladores de hardware de Windows. Protegido para evitar fallos de dispositivos.",
        "windows.old": "Copia de seguridad de una versión anterior de Windows. Si todo funciona bien, puedes limpiarla desde el Liberador de espacio.",
        "appdata": "Configuración, cachés y datos locales de tus aplicaciones instaladas. Entra dentro para revisar cachés sin borrar la carpeta raíz.",
        "temp": "Archivos temporales de aplicaciones y del sistema. Por lo general es seguro limpiar los antiguos.",
        "cache": "Caché temporal de aplicaciones o navegadores para cargar más rápido; normalmente puede vaciarse sin perder datos.",
        "crashdumps": "Volcados de memoria generados tras cierres inesperados de programas. Se pueden eliminar si no estás depurando un fallo.",
        "downloads": "Tu carpeta de Descargas: suele acumular instaladores antiguos, comprimidos y vídeos olvidados.",
        "videos": "Grabaciones, clips y capturas de pantalla: los archivos multimedia suelen ocupar decenas de GB.",
        "programdata": "Datos compartidos por tus programas instalados. Protegida contra borrado accidental.",
        "program files": "Carpeta oficial de instalación de programas de Windows. Usa Desinstalar programas en vez de borrar carpetas.",
        "$recycle.bin": "Papelera de Reciclaje de Windows. Puedes vaciarla desde el escritorio si ya no necesitas recuperar archivos.",
        "node_modules": "Dependencias descargadas de proyectos JavaScript/Node.js. Puedes borrarlas si ya no trabajas en ese proyecto.",
        "venv": "Entorno virtual de Python de un proyecto de desarrollo. Se puede recrear fácilmente con pip si no lo usas.",
    },
    "en": {
        "winsxs": "Windows Component Store (updates and system file backups). Naturally takes several GB; never delete manually (use DISM/Disk Cleanup).",
        "softwaredistribution": "Windows Update download cache. Grows after updates; do not delete manually while Windows Update is active.",
        "system volume information": "System Restore points and internal NTFS metadata. Protected by Windows; do not touch manually.",
        "hiberfil.sys": "Windows hibernation and Fast Startup file (proportional to RAM). Protected by Windows.",
        "pagefile.sys": "Windows virtual memory paging file. Protected and required for system stability.",
        "swapfile.sys": "Lightweight swap file used by modern Windows apps. Protected by Windows.",
        "installer": "Installer/uninstaller packages (.msi/.msp). Do not delete or app uninstalls/repairs will break.",
        "driverstore": "Official Windows hardware driver repository. Protected to prevent device failures.",
        "windows.old": "Backup of a previous Windows installation. If everything works fine, clean it via Disk Cleanup.",
        "appdata": "Settings, caches, and local data for installed apps. Drill inside to review caches without deleting the root folder.",
        "temp": "Temporary files created by Windows and apps. Usually safe to clean older files.",
        "cache": "Temporary app or browser cache for faster loading; usually safe to clear without losing personal data.",
        "crashdumps": "Memory crash dumps created after unexpected app crashes. Safe to remove if you are not debugging.",
        "downloads": "Your Downloads folder: often accumulates old installers, archives, and forgotten media.",
        "videos": "Recordings, clips, and screen captures: media files quickly take tens of GB.",
        "programdata": "Shared application data. Protected against accidental deletion.",
        "program files": "Official Windows program installation folder. Uninstall apps properly instead of deleting folders.",
        "$recycle.bin": "Windows Recycle Bin. Empty it from the desktop if you no longer need to recover deleted files.",
        "node_modules": "Downloaded dependencies for a JavaScript/Node.js project. Safe to remove if you are done with the project.",
        "venv": "Python virtual environment for a dev project. Easily recreated with pip if unused.",
    },
    "ca": {
        "winsxs": "Magatzem de components de Windows (actualitzacions i còpies del sistema). És normal que ocupi diversos GB; no l'esborris manualment.",
        "softwaredistribution": "Memòria cau de descàrregues de Windows Update. No l'esborris manualment mentre Windows Update estigui actiu.",
        "system volume information": "Punts de restauració i metadades internes d'NTFS. Protegida pel sistema; no convé tocar-la.",
        "hiberfil.sys": "Fitxer d'hibernació i inici ràpid de Windows (proporcional a la RAM). Protegit pel sistema.",
        "pagefile.sys": "Fitxer de paginació (memòria virtual de Windows). Protegit i necessari per a l'estabilitat.",
        "swapfile.sys": "Fitxer d'intercanvi lleuger per a aplicacions modernes de Windows. Protegit pel sistema.",
        "installer": "Paquets d'instal·lació i desinstal·lació (.msi/.msp). No convé esborrar-lo o fallaran desinstal·lacions.",
        "driverstore": "Repositori oficial de controladors de maquinari de Windows. Protegit per evitar fallades.",
        "windows.old": "Còpia de seguretat d'una versió anterior de Windows. Es pot netejar amb l'Alliberador d'espai.",
        "appdata": "Configuració, memòries cau i dades locals d'aplicacions. Entra-hi per revisar memòries cau sense esborrar l'arrel.",
        "temp": "Fitxers temporals d'aplicacions i del sistema. Normalment és segur netejar els antics.",
        "cache": "Memòria cau temporal per carregar més ràpid; normalment es pot buidar sense perdre dades personals.",
        "crashdumps": "Bolcats de memòria després de tancaments inesperats. Es poden eliminar si no depures cap fallada.",
        "downloads": "La teva carpeta de Descàrregues: sol acumular instal·ladors antics, comprimits i vídeos.",
        "videos": "Enregistraments, clips i captures de pantalla: els fitxers multimèdia solen ocupar desenes de GB.",
        "programdata": "Dades compartides pels programes instal·lats. Protegida contra esborrat accidental.",
        "program files": "Carpeta oficial de programes de Windows. Fes servir Desinstal·lar programes en lloc d'esborrar carpetes.",
        "$recycle.bin": "Paperera de Reciclatge de Windows. Pots buidar-la des de l'escriptori si ja no necessites recuperar fitxers.",
        "node_modules": "Dependències descarregades de projectes JavaScript/Node.js. Es poden esborrar si ja no hi treballes.",
        "venv": "Entorn virtual de Python d'un projecte de desenvolupament. Es pot recrear fàcilment amb pip.",
    },
}

_STORAGE_KEY_ALIASES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("winsxs",), "winsxs"),
    (("softwaredistribution",), "softwaredistribution"),
    (("system volume information",), "system volume information"),
    (("hiberfil.sys",), "hiberfil.sys"),
    (("pagefile.sys",), "pagefile.sys"),
    (("swapfile.sys",), "swapfile.sys"),
    (("windows\\installer",), "installer"),
    (("driverstore",), "driverstore"),
    (("windows.old",), "windows.old"),
    (("appdata",), "appdata"),
    (("crashdumps",), "crashdumps"),
    (("gpucache", "code cache", "dxcache", "d3dscache", "shadercache", "cache"), "cache"),
    (("temp", "tmp"), "temp"),
    (("downloads", "descargas", "descàrregues"), "downloads"),
    (("videos", "vídeos", "captures", "capturas"), "videos"),
    (("programdata",), "programdata"),
    (("program files (x86)", "program files"), "program files"),
    (("$recycle.bin",), "$recycle.bin"),
    (("node_modules",), "node_modules"),
    ((".venv", "venv"), "venv"),
)


def explain_storage_item(node: StorageNode) -> str:
    """Devuelve una explicación clara de por qué un archivo o carpeta ocupa espacio."""
    lang = get_language()
    tr_map = _STORAGE_EXPLANATIONS.get(lang, _STORAGE_EXPLANATIONS["es"])
    name_low = node.name.lower()
    path_low = node.path.lower()

    for patterns, key in _STORAGE_KEY_ALIASES:
        if any(pat == name_low or pat in path_low.split("\\")[-2:] or ( "\\" in pat and pat in path_low) for pat in patterns):
            return tr_map[key]

    if node.protected:
        if lang == "en":
            return f"Protected system item ({node.protected_reason}). Do not delete manually."
        if lang == "ca":
            return f"Element protegit del sistema ({node.protected_reason}). No l'esborris manualment."
        return f"Elemento protegido del sistema ({node.protected_reason}). No conviene borrarlo manualmente."

    if lang == "en":
        return "User/application folder or file. Review its contents or click 'What is this? (AI)' for details."
    if lang == "ca":
        return "Carpeta o fitxer d'usuari/aplicació. Revisa'n el contingut o prem 'Què és això? (IA)' per a més detalls."
    return "Carpeta o archivo de usuario/aplicación. Revisa su contenido o pulsa '¿Qué es esto? (IA)' para analizarlo."
