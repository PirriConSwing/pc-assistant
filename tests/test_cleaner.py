"""Pruebas unitarias para la limpieza segura en lista blanca."""

import os
import time
from pathlib import Path

from pc_assistant.cleaner import execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.policy import PolicyEngine, RiskLevel


def test_plan_and_execute_safe_cleanup_respects_age_and_dry_run(tmp_path: Path) -> None:
    old_file = tmp_path / "old.tmp"
    new_file = tmp_path / "new.tmp"
    old_file.write_bytes(b"a" * 1024)
    new_file.write_bytes(b"b" * 512)

    # Hacer old_file 48 horas más antiguo
    old_ts = time.time() - (48 * 3600)
    os.utime(old_file, (old_ts, old_ts))

    plan = plan_safe_cleanup(targets=[tmp_path], min_age_hours=24)
    assert plan.risk_level == RiskLevel.SAFE_AUTO
    assert str(old_file.resolve()) in plan.affected_items
    assert str(new_file.resolve()) not in plan.affected_items
    assert plan.estimated_bytes_freed == 1024

    engine = PolicyEngine(auto_execute_safe=True)

    # Dry-run no borra archivos
    dry_res = execute_safe_cleanup(plan, policy_engine=engine, dry_run=True)
    assert dry_res.dry_run is True
    assert len(dry_res.deleted_files) == 1
    assert old_file.exists()

    # Ejecución real borra solo old_file
    real_res = execute_safe_cleanup(plan, policy_engine=engine, dry_run=False)
    assert real_res.dry_run is False
    assert len(real_res.deleted_files) == 1
    assert real_res.bytes_freed == 1024
    assert not old_file.exists()
    assert new_file.exists()


def test_cleanup_skips_files_outside_whitelist(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()

    secret = outside / "important.txt"
    secret.write_text("no borrar", encoding="utf-8")

    plan = plan_safe_cleanup(targets=[allowed], min_age_hours=0)
    # Inyectamos maliciosamente un archivo fuera de la raíz permitida
    plan.affected_items.append(str(secret.resolve()))

    engine = PolicyEngine(auto_execute_safe=True)
    res = execute_safe_cleanup(plan, policy_engine=engine, dry_run=False)

    assert str(secret.resolve()) in res.skipped_files
    assert secret.exists()
