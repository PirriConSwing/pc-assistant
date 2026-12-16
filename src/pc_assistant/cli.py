"""CLI de diagnóstico y verificación para la Fase 1 de pc-assistant."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from pc_assistant.actions import (
    execute_organize_folder,
    list_startup_apps,
    plan_organize_folder,
)
from pc_assistant.cleaner import execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.config import get_settings
from pc_assistant.monitor import collect_snapshot, format_snapshot_text
from pc_assistant.policy import PolicyEngine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pc-assistant",
        description="Asistente personal para optimizar y automatizar tareas en Windows.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Muestra métricas en tiempo real del sistema.")
    p_status.add_argument("--top", type=int, default=5, help="Número de procesos top a mostrar.")
    p_status.add_argument("--json", action="store_true", dest="as_json", help="Salida en formato JSON.")

    p_clean = sub.add_parser("clean", help="Limpia temporales seguros en lista blanca.")
    p_clean.add_argument("--dry-run", action="store_true", help="Solo muestra qué se borraría sin borrar nada.")
    p_clean.add_argument("--min-age-hours", type=int, default=None, help="Antigüedad mínima en horas.")

    sub.add_parser("startup", help="Lista programas configurados al inicio de Windows.")

    p_org = sub.add_parser("organize", help="Previsualiza u organiza archivos de una carpeta por categoría.")
    p_org.add_argument("directory", type=Path, help="Carpeta a organizar.")
    p_org.add_argument("--apply", action="store_true", help="Aplica los movimientos tras confirmar.")
    p_org.add_argument("--yes", action="store_true", help="Confirma sin preguntar interactivamente.")

    p_ui = sub.add_parser("ui", help="Inicia la app de escritorio con bandeja del sistema y chat rápido.")
    p_ui.add_argument("--minimized", action="store_true", help="Arranca minimizada en la bandeja del sistema.")

    args = parser.parse_args(argv)
    settings = get_settings()
    policy = PolicyEngine(auto_execute_safe=settings.auto_clean_safe_temp)

    if args.command == "status":
        snap = collect_snapshot(settings=settings, top_n=args.top)
        if args.as_json:
            print(json.dumps(asdict(snap), indent=2, ensure_ascii=False))
        else:
            print(format_snapshot_text(snap))
        return 0

    if args.command == "clean":
        min_age = args.min_age_hours if args.min_age_hours is not None else settings.safe_temp_min_age_hours
        plan = plan_safe_cleanup(min_age_hours=min_age)
        print(plan.summary)
        result = execute_safe_cleanup(plan, policy_engine=policy, dry_run=args.dry_run)
        mb_freed = round(result.bytes_freed / (1024**2), 2)
        mode = "DRY-RUN" if result.dry_run else "EJECUTADO"
        print(f"[{mode}] Archivos: {len(result.deleted_files)} | Omitidos: {len(result.skipped_files)} | Espacio: {mb_freed} MB")
        return 0

    if args.command == "startup":
        apps = list_startup_apps()
        if not apps:
            print("No se encontraron programas de inicio en HKCU\\Run.")
        else:
            for app in apps:
                print(f"- {app.name}: {app.command}")
        return 0

    if args.command == "organize":
        plan = plan_organize_folder(args.directory)
        print(plan.summary)
        for item in plan.affected_items[:20]:
            print(f"  {item}")
        if len(plan.affected_items) > 20:
            print(f"  ... y {len(plan.affected_items) - 20} más")

        if not args.apply or not plan.affected_items:
            print("Modo vista previa (usa --apply para ejecutar).")
            return 0

        approved = args.yes
        if not approved:
            answer = input("¿Confirmas mover estos archivos? [s/N]: ").strip().lower()
            approved = answer in {"s", "si", "sí", "y", "yes"}
        if not approved:
            print("Operación cancelada.")
            return 0

        result = execute_organize_folder(plan, policy_engine=policy, approved=True)
        print(f"Movidos: {len(result.moved)} | Omitidos: {len(result.skipped)}")
        return 0

    if args.command == "ui":
        from pc_assistant.ui.app import run_desktop_app

        return run_desktop_app(start_minimized=args.minimized)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
