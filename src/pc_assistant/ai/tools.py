"""Herramientas locales expuestas al modelo de IA bajo control estricto de PolicyEngine."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import psutil

from pc_assistant.actions import (
    list_startup_apps,
    plan_kill_process,
    plan_organize_folder,
    plan_toggle_startup_app,
)
from pc_assistant.cleaner import execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.config import Settings
from pc_assistant.monitor import collect_snapshot, format_snapshot_text
from pc_assistant.network.devices import scan_lan_devices
from pc_assistant.network.monitor import collect_network_snapshot, scan_wifi_channels
from pc_assistant.network.optimizer import (
    benchmark_dns,
    flush_dns,
    plan_change_dns,
    plan_nic_gaming_optimization,
)
from pc_assistant.network.router_adapter import plan_toggle_device_block
from pc_assistant.optimizer import analyze_software_optimization
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel


class AssistantToolkit:
    """Agrupa las herramientas que la IA puede invocar sin saltarse nunca la política."""

    def __init__(self, settings: Settings, policy: PolicyEngine) -> None:
        self.settings = settings
        self.policy = policy
        self.pending_plan: ActionPlan | None = None

    def reset_turn(self) -> None:
        """Limpia cualquier plan pendiente antes de un nuevo turno de conversación."""
        self.pending_plan = None

    def get_system_status(self, top_n: int = 5) -> str:
        """Obtiene el estado actual del PC: CPU, RAM, espacio en discos, procesos top y alertas."""
        snap = collect_snapshot(settings=self.settings, top_n=max(1, min(top_n, 15)), cpu_interval=0.15)
        return format_snapshot_text(snap)

    def get_startup_apps(self) -> str:
        """Lista los programas configurados para arrancar con Windows (HKCU\\Run) con su estado activa/desactivada."""
        apps = list_startup_apps()
        if not apps:
            return "No se encontraron programas de inicio en HKCU\\Run."
        return "\n".join(
            f"- {app.name} [{'Activa' if app.enabled else 'Desactivada'}]: {app.command}"
            for app in apps
        )

    def get_software_optimization_advice(self, focus_app: str | None = "") -> str:
        """Analiza procesos pesados activos y devuelve ajustes concretos y alternativas más ligeras (Chrome, Discord, juegos, etc.)."""
        return analyze_software_optimization(focus_app=focus_app or "")

    def propose_toggle_startup_app(self, app_name: str, enable: bool) -> str:
        """Prepara un plan dry-run para activar o desactivar una app del inicio de Windows. Requiere confirmación en pantalla."""
        plan = plan_toggle_startup_app(app_name=app_name, enable=enable, policy_engine=self.policy)
        if plan.risk_level == RiskLevel.BLOCKED:
            return f"BLOQUEADO POR SEGURIDAD: {plan.summary}."
        self.pending_plan = plan
        return f"Plan creado (requiere confirmación del usuario en pantalla): {plan.summary}."

    def get_network_diagnostics(self) -> str:
        """Diagnostica la red actual: adaptador, IP, router, ping 2 saltos, procesos activos y cuello de botella."""
        snap = collect_network_snapshot(include_ping=True)
        procs = ", ".join(f"{p.name}({p.connections})" for p in snap.top_network_processes[:5]) or "ninguno"
        return (
            f"Adaptador: {snap.adapter_name} ({snap.link_speed}) | IP: {snap.local_ip} | Router: {snap.gateway_ip}\n"
            f"Tráfico actual: bajada {snap.download_mbps} Mbps, subida {snap.upload_mbps} Mbps\n"
            f"Diagnóstico: {snap.bottleneck_diagnosis}\n"
            f"Procesos con más conexiones: {procs}"
        )

    def scan_lan_devices_tool(self) -> str:
        """Lista los dispositivos conectados actualmente en la red local (ARP + escaneo rápido)."""
        devices = scan_lan_devices(active_sweep=False)
        if not devices:
            return "No se detectaron dispositivos en la tabla local."
        return "\n".join(
            f"- {d.alias or d.hostname or d.ip} ({d.ip}, {d.mac}, {d.vendor})"
            for d in devices[:20]
        )

    def scan_wifi_channels_tool(self) -> str:
        """Analiza canales Wi-Fi cercanos y sugiere los menos saturados."""
        res = scan_wifi_channels()
        return res.message

    def benchmark_dns_tool(self) -> str:
        """Compara la latencia de Cloudflare, Google y Quad9 desde este PC."""
        entries = benchmark_dns()
        return "\n".join(
            f"- {e.name} ({e.primary}): {e.latency_ms} ms" if e.latency_ms is not None else f"- {e.name}: sin respuesta"
            for e in entries
        )

    def run_flush_dns(self) -> str:
        """Vacía la caché DNS de Windows (acción segura)."""
        return flush_dns(self.policy)

    def propose_nic_gaming_optimization(self) -> str:
        """Propone desactivar modos de ahorro de energía en la tarjeta de red activa con backup y confirmación."""
        plan = plan_nic_gaming_optimization()
        if plan.risk_level == RiskLevel.READ_ONLY:
            return plan.summary
        self.pending_plan = plan
        return f"Plan creado (requiere confirmación y UAC): {plan.summary}. Cambios: {', '.join(plan.affected_items)}."

    def propose_change_dns(self, primary: str = "1.1.1.1", secondary: str = "1.0.0.1") -> str:
        """Propone cambiar los servidores DNS del adaptador activo con backup reversible y confirmación."""
        plan = plan_change_dns(primary=primary, secondary=secondary)
        self.pending_plan = plan
        return f"Plan creado (requiere confirmación y UAC): {plan.summary}."

    def propose_block_lan_device(self, mac: str, block: bool = True) -> str:
        """Propone pausar o desbloquear un dispositivo de la LAN en el router (protege este PC y el router)."""
        plan = plan_toggle_device_block(mac=mac, block=block, policy_engine=self.policy)
        if plan.risk_level == RiskLevel.BLOCKED:
            return f"BLOQUEADO POR SEGURIDAD: {plan.summary}"
        self.pending_plan = plan
        return f"Plan creado (requiere confirmación en pantalla): {plan.summary}."

    def preview_safe_cleanup(self, min_age_hours: int = 24) -> str:
        """Simula (dry-run) cuántos archivos y MB se liberarían limpiando temporales seguros sin borrar nada."""
        plan = plan_safe_cleanup(min_age_hours=min_age_hours)
        res = execute_safe_cleanup(plan, policy_engine=self.policy, dry_run=True)
        mb = round(res.bytes_freed / (1024**2), 2)
        return f"Vista previa: {len(res.deleted_files)} archivo(s) temporales ({mb} MB) con antigüedad >= {min_age_hours}h."

    def run_safe_cleanup(self, min_age_hours: int = 24) -> str:
        """Ejecuta limpieza automática de archivos temporales seguros en lista blanca."""
        plan = plan_safe_cleanup(min_age_hours=min_age_hours)
        res = execute_safe_cleanup(plan, policy_engine=self.policy, dry_run=False)
        mb = round(res.bytes_freed / (1024**2), 2)
        return (
            f"Limpieza segura ejecutada: {len(res.deleted_files)} archivo(s) eliminados, "
            f"{len(res.skipped_files)} omitidos, {mb} MB liberados."
        )

    def propose_organize_folder(self, directory_path: str) -> str:
        """Prepara un plan dry-run para organizar archivos de una carpeta. Nunca mueve sin confirmación del usuario."""
        try:
            plan = plan_organize_folder(Path(directory_path))
        except FileNotFoundError as exc:
            return f"Error: {exc}"

        if not plan.affected_items:
            return f"No hay archivos sueltos para organizar en {directory_path}."

        self.pending_plan = plan
        preview = ", ".join(plan.affected_items[:8])
        return (
            f"Plan creado (requiere confirmación del usuario en pantalla): {plan.summary}. "
            f"Ejemplos: {preview}."
        )

    def propose_kill_process(self, pid: int) -> str:
        """Prepara un plan dry-run para finalizar un proceso por PID. Bloquea procesos críticos y de undervolt."""
        try:
            plan = plan_kill_process(pid=pid, policy_engine=self.policy)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            return f"No se pudo inspeccionar el proceso PID {pid}: {exc}"

        if plan.risk_level == RiskLevel.BLOCKED:
            return f"BLOQUEADO POR SEGURIDAD: {plan.summary}. No se permite finalizar este proceso."

        self.pending_plan = plan
        return f"Plan creado (requiere confirmación del usuario en pantalla): {plan.summary}."

    def as_callables(self) -> list[Callable[..., Any]]:
        """Devuelve la lista de funciones registrables en tool calling."""
        return [
            self.get_system_status,
            self.get_startup_apps,
            self.get_software_optimization_advice,
            self.get_network_diagnostics,
            self.scan_lan_devices_tool,
            self.scan_wifi_channels_tool,
            self.benchmark_dns_tool,
            self.run_flush_dns,
            self.preview_safe_cleanup,
            self.run_safe_cleanup,
            self.propose_organize_folder,
            self.propose_kill_process,
            self.propose_toggle_startup_app,
            self.propose_nic_gaming_optimization,
            self.propose_change_dns,
            self.propose_block_lan_device,
        ]
