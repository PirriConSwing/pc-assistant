"""Monitoreo en tiempo real de recursos del PC (CPU, RAM, disco y procesos)."""

from __future__ import annotations

from dataclasses import dataclass, field
import subprocess

import psutil

from pc_assistant.config import Settings, get_settings

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(slots=True)
class ProcessInfo:
    """Información resumida de un proceso en ejecución."""

    pid: int
    name: str
    cpu_percent: float
    memory_mb: float
    memory_percent: float


@dataclass(slots=True)
class DiskInfo:
    """Uso de espacio de una partición o unidad."""

    device: str
    mountpoint: str
    total_gb: float
    used_gb: float
    free_gb: float
    percent: float


@dataclass(slots=True)
class GpuInfo:
    """Métricas de uso, VRAM y temperatura de la GPU."""

    name: str
    util_percent: float
    vram_used_mb: float
    vram_total_mb: float
    temp_c: float | None = None
    available: bool = True


@dataclass(slots=True)
class SystemSnapshot:
    """Foto instantánea del estado del ordenador."""

    cpu_percent: float
    cpu_cores_logical: int
    cpu_cores_physical: int
    ram_total_gb: float
    ram_used_gb: float
    ram_available_gb: float
    ram_percent: float
    disks: list[DiskInfo] = field(default_factory=list)
    top_memory_processes: list[ProcessInfo] = field(default_factory=list)
    top_cpu_processes: list[ProcessInfo] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)
    gpu: GpuInfo | None = None


def _bytes_to_gb(num_bytes: int) -> float:
    return round(num_bytes / (1024**3), 2)


def _collect_disks() -> list[DiskInfo]:
    disks: list[DiskInfo] = []
    seen_mounts: set[str] = set()
    for part in psutil.disk_partitions(all=False):
        if part.mountpoint in seen_mounts:
            continue
        # Ignora unidades ópticas vacías o sistemas de archivos inaccesibles
        if "cdrom" in part.opts.lower() or not part.fstype:
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        seen_mounts.add(part.mountpoint)
        disks.append(
            DiskInfo(
                device=part.device,
                mountpoint=part.mountpoint,
                total_gb=_bytes_to_gb(usage.total),
                used_gb=_bytes_to_gb(usage.used),
                free_gb=_bytes_to_gb(usage.free),
                percent=round(usage.percent, 1),
            )
        )
    return disks


def parse_nvidia_smi_output(text: str) -> GpuInfo | None:
    """Parsea la salida CSV de nvidia-smi (nombre, util%, vram_usada_mb, vram_total_mb, temp_c)."""
    for line in (text or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            name = parts[0]
            util = round(float(parts[1]), 1)
            used_mb = round(float(parts[2]), 1)
            total_mb = round(float(parts[3]), 1)
            temp_c: float | None = None
            if len(parts) >= 5 and parts[4] and parts[4].lower() not in {"n/a", "[not supported]"}:
                temp_c = round(float(parts[4]), 1)
            return GpuInfo(
                name=name,
                util_percent=util,
                vram_used_mb=used_mb,
                vram_total_mb=total_mb,
                temp_c=temp_c,
                available=True,
            )
        except ValueError:
            continue
    return None


def _collect_gpu() -> GpuInfo:
    """Lee métricas de GPU vía nvidia-smi; si no está disponible, devuelve available=False sin bloquear."""
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=CREATE_NO_WINDOW,
        )
        if proc.returncode == 0:
            parsed = parse_nvidia_smi_output(proc.stdout)
            if parsed is not None:
                return parsed
    except Exception:
        pass
    return GpuInfo(name="", util_percent=0.0, vram_used_mb=0.0, vram_total_mb=0.0, temp_c=None, available=False)


def _collect_processes(top_n: int = 5) -> tuple[list[ProcessInfo], list[ProcessInfo]]:
    procs: list[ProcessInfo] = []
    for proc in psutil.process_iter(attrs=["pid", "name", "cpu_percent", "memory_info", "memory_percent"]):
        try:
            info = proc.info
            mem_info = info.get("memory_info")
            mem_mb = round((mem_info.rss / (1024**2)), 1) if mem_info else 0.0
            procs.append(
                ProcessInfo(
                    pid=int(info["pid"]),
                    name=str(info.get("name") or "unknown"),
                    cpu_percent=round(float(info.get("cpu_percent") or 0.0), 1),
                    memory_mb=mem_mb,
                    memory_percent=round(float(info.get("memory_percent") or 0.0), 1),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    top_mem = sorted(procs, key=lambda p: p.memory_mb, reverse=True)[:top_n]
    top_cpu = sorted(procs, key=lambda p: p.cpu_percent, reverse=True)[:top_n]
    return top_mem, top_cpu


def collect_snapshot(
    settings: Settings | None = None,
    top_n: int = 5,
    cpu_interval: float = 0.2,
) -> SystemSnapshot:
    """Recoge métricas actuales de CPU, RAM, discos y procesos principales."""
    cfg = settings or get_settings()
    cpu_pct = round(psutil.cpu_percent(interval=cpu_interval), 1)
    vm = psutil.virtual_memory()
    disks = _collect_disks()
    top_mem, top_cpu = _collect_processes(top_n=top_n)
    gpu_info = _collect_gpu()

    alerts: list[str] = []
    if cpu_pct >= cfg.cpu_alert_threshold:
        alerts.append(f"CPU alta: {cpu_pct}% (umbral {cfg.cpu_alert_threshold}%)")
    if vm.percent >= cfg.ram_alert_threshold:
        alerts.append(f"RAM alta: {vm.percent:.1f}% (umbral {cfg.ram_alert_threshold}%)")
    for disk in disks:
        if disk.percent >= cfg.disk_alert_threshold:
            alerts.append(
                f"Disco {disk.mountpoint} casi lleno: {disk.percent}% ({disk.free_gb} GB libres)"
            )

    return SystemSnapshot(
        cpu_percent=cpu_pct,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        cpu_cores_physical=psutil.cpu_count(logical=False) or 1,
        ram_total_gb=_bytes_to_gb(vm.total),
        ram_used_gb=_bytes_to_gb(vm.used),
        ram_available_gb=_bytes_to_gb(vm.available),
        ram_percent=round(vm.percent, 1),
        disks=disks,
        top_memory_processes=top_mem,
        top_cpu_processes=top_cpu,
        alerts=alerts,
        gpu=gpu_info,
    )


def format_snapshot_text(snapshot: SystemSnapshot) -> str:
    """Formatea un resumen legible del estado del sistema."""
    lines = [
        f"CPU: {snapshot.cpu_percent}% ({snapshot.cpu_cores_physical}F/{snapshot.cpu_cores_logical}L)",
        f"RAM: {snapshot.ram_used_gb}/{snapshot.ram_total_gb} GB ({snapshot.ram_percent}%, libre: {snapshot.ram_available_gb} GB)",
        "Discos:",
    ]
    if snapshot.gpu and snapshot.gpu.available:
        temp_str = f", {snapshot.gpu.temp_c}°C" if snapshot.gpu.temp_c is not None else ""
        lines.insert(
            2,
            f"GPU: {snapshot.gpu.name} — {snapshot.gpu.util_percent}% "
            f"(VRAM {round(snapshot.gpu.vram_used_mb / 1024, 1)}/{round(snapshot.gpu.vram_total_mb / 1024, 1)} GB{temp_str})",
        )
    for d in snapshot.disks:
        lines.append(f"  - {d.mountpoint}: {d.used_gb}/{d.total_gb} GB ({d.percent}%, libre: {d.free_gb} GB)")

    if snapshot.top_memory_processes:
        lines.append("Top procesos por RAM:")
        for p in snapshot.top_memory_processes:
            lines.append(f"  - {p.name} (PID {p.pid}): {p.memory_mb} MB ({p.memory_percent}%)")

    if snapshot.alerts:
        lines.append("Alertas:")
        for alert in snapshot.alerts:
            lines.append(f"  ! {alert}")
    else:
        lines.append("Alertas: ninguna (sistema saludable)")

    return "\n".join(lines)
