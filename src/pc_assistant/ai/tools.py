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

    def get_software_optimization_advice(self, focus_app: str = "") -> str:
        """Analiza procesos pesados activos y devuelve ajustes concretos y alternativas más ligeras (Chrome, Discord, juegos, etc.)."""
        return analyze_software_optimization(focus_app=focus_app)

    def propose_toggle_startup_app(self, app_name: str, enable: bool) -> str:
        """Prepara un plan dry-run para activar o desactivar una app del inicio de Windows. Requiere confirmación en pantalla."""
        plan = plan_toggle_startup_app(app_name=app_name, enable=enable, policy_engine=self.policy)
        if plan.risk_level == RiskLevel.BLOCKED:
            return f"BLOQUEADO POR SEGURIDAD: {plan.summary}."
        self.pending_plan = plan
        return f"Plan creado (requiere confirmación del usuario en pantalla): {plan.summary}."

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
            self.preview_safe_cleanup,
            self.run_safe_cleanup,
            self.propose_organize_folder,
            self.propose_kill_process,
            self.propose_toggle_startup_app,
        ]
