"""Enrutador local de comandos para el chat rápido (base para conectar Gemini en Fase 3)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pc_assistant.actions import (
    execute_kill_process,
    execute_organize_folder,
    execute_toggle_startup_app,
    list_startup_apps,
    plan_organize_folder,
)
from pc_assistant.cleaner import execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.config import Settings
from pc_assistant.monitor import collect_snapshot, format_snapshot_text
from pc_assistant.network.monitor import collect_network_snapshot
from pc_assistant.network.optimizer import (
    execute_change_dns,
    execute_nic_gaming_optimization,
    execute_restore_network_backup,
)
from pc_assistant.network.router_adapter import (
    build_configured_router_adapter,
    execute_toggle_device_block,
)
from pc_assistant.optimizer import analyze_software_optimization
from pc_assistant.policy import ActionPlan, PolicyEngine


@dataclass(slots=True)
class ChatResponse:
    """Respuesta del chat con soporte para acciones pendientes de confirmación."""

    text: str
    pending_plan: ActionPlan | None = None


HELP_TEXT = (
    "Comandos locales disponibles (Fase 2):\n"
    "• estado — Muestra CPU, RAM, discos y procesos top\n"
    "• vista previa limpieza — Escanea temporales seguros sin borrar\n"
    "• limpiar — Ejecuta limpieza automática de temporales seguros (>24h)\n"
    "• inicio — Lista programas al arranque de Windows\n"
    "• organizar <ruta> — Previsualiza organización de archivos (pide confirmación)\n"
    "• ayuda — Muestra esta lista\n\n"
    "Nota: En la Fase 3 conectaré este chat a Gemini API para conversación libre y diagnóstico inteligente."
)


def handle_local_message(
    message: str,
    settings: Settings,
    policy: PolicyEngine,
) -> ChatResponse:
    """Procesa un mensaje del usuario usando el motor local determinista."""
    raw = message.strip()
    lower = raw.lower()

    if not raw:
        return ChatResponse(text="Escribe un comando o consulta. Usa 'ayuda' para ver opciones.")

    if lower in {"ayuda", "help", "?"}:
        return ChatResponse(text=HELP_TEXT)

    if lower.startswith("organizar ") or lower.startswith("organize "):
        target_str = raw.split(" ", 1)[1].strip().strip('"').strip("'")
        target = Path(target_str)
        try:
            plan = plan_organize_folder(target)
        except FileNotFoundError as exc:
            return ChatResponse(text=f"No se pudo planificar: {exc}")

        if not plan.affected_items:
            return ChatResponse(text=f"No hay archivos sueltos que organizar en {target}.")

        preview = "\n".join(f"• {item}" for item in plan.affected_items[:12])
        if len(plan.affected_items) > 12:
            preview += f"\n... y {len(plan.affected_items) - 12} más."
        return ChatResponse(
            text=f"{plan.summary}\n{preview}\n\nConfirma en el cuadro de diálogo para ejecutar.",
            pending_plan=plan,
        )

    if any(k in lower for k in ("optimiz", "alternativ", "liger", "juego", "gaming", "chrome", "discord")):
        return ChatResponse(text=analyze_software_optimization())

    if any(k in lower for k in ("red", "network", "ping", "latencia", "wifi", "internet", "router")):
        net = collect_network_snapshot(include_ping=True)
        procs = ", ".join(f"{p.name}({p.connections})" for p in net.top_network_processes[:5]) or "ninguno"
        return ChatResponse(
            text=(
                f"Diagnóstico de red ({net.adapter_name}, {net.link_speed}):\n"
                f"• IP local: {net.local_ip} | Router: {net.gateway_ip}\n"
                f"• Tráfico: bajada {net.download_mbps} Mbps / subida {net.upload_mbps} Mbps\n"
                f"• Estado: {net.bottleneck_diagnosis}\n"
                f"• Procesos con más conexiones: {procs}"
            )
        )

    if any(k in lower for k in ("estado", "status", "cpu", "ram", "disco", "rendimiento")):
        snap = collect_snapshot(settings=settings, top_n=5, cpu_interval=0.15)
        return ChatResponse(text=format_snapshot_text(snap))

    if any(k in lower for k in ("inicio", "startup", "arranque")):
        apps = list_startup_apps()
        if not apps:
            return ChatResponse(text="No se encontraron programas de inicio en HKCU\\Run.")
        lines = ["Programas al inicio de Windows (HKCU\\Run):"]
        for app in apps:
            lines.append(f"• {app.name}: {app.command}")
        return ChatResponse(text="\n".join(lines))

    if "limp" in lower or "clean" in lower or "temp" in lower:
        dry_run = any(k in lower for k in ("vista previa", "preview", "dry", "simula", "ver"))
        plan = plan_safe_cleanup(min_age_hours=settings.safe_temp_min_age_hours)
        result = execute_safe_cleanup(plan, policy_engine=policy, dry_run=dry_run)
        mb = round(result.bytes_freed / (1024**2), 2)
        tag = "Vista previa (dry-run)" if dry_run else "Limpieza ejecutada"
        return ChatResponse(
            text=(
                f"{tag}: {len(result.deleted_files)} archivo(s) "
                f"({mb} MB) | Omitidos: {len(result.skipped_files)}."
            )
        )

    return ChatResponse(
        text=(
            f"No reconocí el comando local '{raw}'.\n"
            "Escribe 'ayuda' para ver los comandos disponibles (en Fase 3 añadiré conversación libre con Gemini)."
        )
    )


def execute_confirmed_plan(plan: ActionPlan, policy: PolicyEngine) -> str:
    """Ejecuta un plan confirmado explícitamente por el usuario desde la UI."""
    if plan.action_type == "organize_files":
        res = execute_organize_folder(plan, policy_engine=policy, approved=True)
        return f"Organización completada: {len(res.moved)} archivo(s) movido(s), {len(res.skipped)} omitido(s)."
    if plan.action_type == "kill_process":
        execute_kill_process(plan, policy_engine=policy, approved=True)
        return f"Proceso finalizado: {plan.summary}."
    if plan.action_type == "toggle_startup_app":
        execute_toggle_startup_app(plan, policy_engine=policy, approved=True)
        return f"Inicio de Windows actualizado: {plan.summary}."
    if plan.action_type == "change_dns":
        ok = execute_change_dns(plan, policy_engine=policy, approved=True)
        return "DNS actualizado con backup guardado." if ok else "Cambio de DNS cancelado en UAC."
    if plan.action_type == "optimize_nic_gaming":
        ok = execute_nic_gaming_optimization(plan, policy_engine=policy, approved=True)
        return "Perfil Gaming NIC aplicado con backup guardado." if ok else "Optimización NIC cancelada en UAC."
    if plan.action_type == "restore_network_backup":
        ok = execute_restore_network_backup(plan, policy_engine=policy, approved=True)
        return "Backup de red restaurado." if ok else "Restauración cancelada en UAC."
    if plan.action_type == "block_lan_device":
        adapter = build_configured_router_adapter()
        _ok, msg = execute_toggle_device_block(plan, policy_engine=policy, adapter=adapter, approved=True)
        return msg
    return f"Acción '{plan.action_type}' confirmada pero sin ejecutor asociado en la UI todavía."
