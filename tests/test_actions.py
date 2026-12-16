"""Pruebas unitarias para acciones con impacto y dry-run obligatorio."""

from pathlib import Path

import pytest

from pc_assistant.actions import execute_organize_folder, plan_organize_folder
from pc_assistant.policy import ConfirmationRequiredError, PolicyEngine, RiskLevel


def test_organize_folder_requires_confirmation_and_moves_safely(tmp_path: Path) -> None:
    img = tmp_path / "foto.png"
    doc = tmp_path / "factura.pdf"
    code = tmp_path / "script.py"
    hidden = tmp_path / ".env"

    img.write_bytes(b"png")
    doc.write_bytes(b"pdf")
    code.write_text("print(1)", encoding="utf-8")
    hidden.write_text("SECRET=1", encoding="utf-8")

    plan = plan_organize_folder(tmp_path)
    assert plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert len(plan.affected_items) == 3

    engine = PolicyEngine(auto_execute_safe=True)

    with pytest.raises(ConfirmationRequiredError):
        execute_organize_folder(plan, policy_engine=engine, approved=False)

    result = execute_organize_folder(plan, policy_engine=engine, approved=True)
    assert len(result.moved) == 3
    assert (tmp_path / "Images" / "foto.png").exists()
    assert (tmp_path / "Documents" / "factura.pdf").exists()
    assert (tmp_path / "Code" / "script.py").exists()
    # Los archivos ocultos no se tocan
    assert hidden.exists()
