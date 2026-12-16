"""Limpieza segura y automatizable de archivos temporales y cachés en lista blanca."""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel


@dataclass(slots=True)
class CleanupResult:
    """Resultado de ejecutar una limpieza segura."""

    dry_run: bool
    deleted_files: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    bytes_freed: int = 0


def get_default_safe_temp_dirs() -> list[Path]:
    """Devuelve rutas temporales de usuario seguras en Windows (lista blanca)."""
    candidates: list[Path] = []
    seen: set[Path] = set()

    raw_paths = [
        tempfile.gettempdir(),
        os.environ.get("TEMP", ""),
        os.environ.get("TMP", ""),
    ]
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        raw_paths.append(str(Path(local_app_data) / "Temp"))

    for raw in raw_paths:
        if not raw:
            continue
        resolved = Path(raw).resolve()
        if resolved.exists() and resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            candidates.append(resolved)

    return candidates


def _is_within_allowed_roots(file_path: Path, allowed_roots: list[Path]) -> bool:
    resolved = file_path.resolve()
    for root in allowed_roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except ValueError:
            continue
    return False


def plan_safe_cleanup(
    targets: list[Path] | None = None,
    min_age_hours: int = 24,
) -> ActionPlan:
    """Escanea directorios temporales en lista blanca y prepara un plan de limpieza."""
    allowed_roots = [p.resolve() for p in (targets if targets is not None else get_default_safe_temp_dirs())]
    cutoff_ts = time.time() - (max(min_age_hours, 0) * 3600)

    candidates: list[str] = []
    total_bytes = 0

    for root in allowed_roots:
        if not root.exists() or not root.is_dir():
            continue
        for dirpath, _, filenames in os.walk(root):
            for fname in filenames:
                fpath = Path(dirpath) / fname
                try:
                    if fpath.is_symlink():
                        continue
                    stat = fpath.stat()
                    if stat.st_mtime <= cutoff_ts:
                        candidates.append(str(fpath))
                        total_bytes += stat.st_size
                except (PermissionError, OSError):
                    continue

    mb_est = round(total_bytes / (1024**2), 2)
    return ActionPlan(
        action_type="clean_safe_temp",
        risk_level=RiskLevel.SAFE_AUTO,
        summary=f"Limpiar {len(candidates)} archivo(s) temporal(es) ({mb_est} MB) con antigüedad >= {min_age_hours}h",
        affected_items=candidates,
        estimated_bytes_freed=total_bytes,
        details={
            "allowed_roots": [str(r) for r in allowed_roots],
            "min_age_hours": min_age_hours,
        },
    )


def execute_safe_cleanup(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    dry_run: bool = False,
    approved: bool = False,
) -> CleanupResult:
    """Ejecuta la limpieza segura verificando lista blanca y política de autonomía."""
    policy_engine.authorize(plan, approved=approved)

    allowed_roots = [Path(r).resolve() for r in plan.details.get("allowed_roots", [])]
    result = CleanupResult(dry_run=dry_run)

    for item in plan.affected_items:
        fpath = Path(item)
        if not allowed_roots or not _is_within_allowed_roots(fpath, allowed_roots):
            result.skipped_files.append(item)
            continue

        try:
            size = fpath.stat().st_size if fpath.exists() else 0
            if dry_run:
                result.deleted_files.append(item)
                result.bytes_freed += size
                continue
            fpath.unlink()
            result.deleted_files.append(item)
            result.bytes_freed += size
        except (PermissionError, FileNotFoundError, OSError):
            result.skipped_files.append(item)

    return result
