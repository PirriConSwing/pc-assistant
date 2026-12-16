"""Pruebas unitarias y headless UI para la pestaña de Integridad de Windows."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.i18n import get_language, set_language
from pc_assistant.integrity import (
    INTEGRITY_CHECKS,
    IntegrityRunResult,
    build_confirmation_prompt,
    clean_command_output,
    execute_integrity_check,
    plan_integrity_check,
    summarize_integrity_output,
)
from pc_assistant.policy import ConfirmationRequiredError, PolicyEngine, RiskLevel
from pc_assistant.ui.integrity_tab import IntegrityTab


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_integrity_plan_requires_confirmation() -> None:
    policy = PolicyEngine(auto_execute_safe=True)
    plan = plan_integrity_check("sfc_scan")

    assert plan.action_type == "run_integrity_check"
    assert plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert "sfc /scannow" in plan.affected_items[0]

    with pytest.raises(ConfirmationRequiredError):
        execute_integrity_check(plan, policy_engine=policy, approved=False)


def test_clean_command_output_decodes_utf16le_and_collapses_carriage_returns() -> None:
    raw_text = "Iniciando examen...\rComprobación 50% \rComprobación 100% completada.\nProtección de recursos de Windows no encontró ninguna infracción de integridad.\n"
    raw_bytes = raw_text.encode("utf-16-le")

    cleaned = clean_command_output(raw_bytes)
    assert "\x00" not in cleaned
    assert "Comprobación 100% completada." in cleaned
    assert "50%" not in cleaned
    assert "no encontró ninguna infracción de integridad" in cleaned


def test_summarize_integrity_output_es_and_en() -> None:
    s1, r1 = summarize_integrity_output(
        "sfc_scan",
        0,
        "Windows Resource Protection did not find any integrity violations.",
    )
    assert "Sistema sano" in s1
    assert r1 is False

    s2, r2 = summarize_integrity_output(
        "sfc_scan",
        0,
        "Protección de recursos de Windows encontró archivos dañados y los reparó correctamente.",
    )
    assert "Reparado" in s2
    assert r2 is True

    s3, r3 = summarize_integrity_output(
        "sfc_scan",
        1,
        "Windows Resource Protection found corrupt files but was unable to fix some of them.",
    )
    assert "no pudo reparar" in s3
    assert r3 is True

    d1, _ = summarize_integrity_output("dism_scan", 0, "No component store corruption detected.")
    assert "sano" in d1

    d2, _ = summarize_integrity_output("dism_scan", 0, "The component store is repairable.")
    assert "RestoreHealth" in d2

    d3, _ = summarize_integrity_output("dism_restore", 0, "La operación de restauración se completó correctamente.")
    assert "restaurado" in d3

    c1, _ = summarize_integrity_output(
        "chkdsk_readonly",
        0,
        "Windows ha comprobado el sistema de archivos y no se encontraron problemas.",
    )
    assert "Disco C: sano" in c1


def test_integrity_tab_headless_rendering_and_translations() -> None:
    _get_app()
    policy = PolicyEngine(auto_execute_safe=True)
    tab = IntegrityTab(policy=policy)

    assert len(tab._check_buttons) == len(INTEGRITY_CHECKS) == 6
    assert tab.output_console.isReadOnly() is True
    assert tab.integrity_loader.isHidden() is True

    prev = get_language()
    try:
        set_language("en")
        tab.apply_translations()
        assert tab._check_buttons["chkdsk_readonly"].text() == "CHKDSK C: (Read-only)"
        assert tab.btn_copy_log.text() == "Copy report"

        set_language("ca")
        tab.apply_translations()
        assert tab._check_buttons["chkdsk_readonly"].text() == "CHKDSK C: (Només lectura)"
    finally:
        set_language(prev)
        tab.apply_translations()

    tab._on_check_finished(
        IntegrityRunResult(
            check_key="dism_check",
            title="DISM CheckHealth",
            success=True,
            exit_code=0,
            summary="Almacén de componentes de Windows sano (sin corrupciones detectadas).",
            raw_output="No component store corruption detected.",
            duration_sec=4.2,
            needs_reboot=False,
        )
    )
    assert "4.2s" in tab.lbl_result_summary.text()
    assert "No component store corruption detected." in tab.output_console.toPlainText()


def test_build_confirmation_prompt_distinguishes_readonly_and_repair() -> None:
    warn_ro, body_ro = build_confirmation_prompt("dism_check")
    assert warn_ro is False
    assert "Solo lectura" in body_ro

    warn_sfc, body_sfc = build_confirmation_prompt("sfc_scan")
    assert warn_sfc is True
    assert "archivos protegidos" in body_sfc
    assert "No apagues" in body_sfc

    warn_dism, body_dism = build_confirmation_prompt("dism_restore")
    assert warn_dism is True
    assert "Windows Update" in body_dism

    warn_full, body_full = build_confirmation_prompt("full_dism_sfc")
    assert warn_full is True
    assert "Windows Update" in body_full
