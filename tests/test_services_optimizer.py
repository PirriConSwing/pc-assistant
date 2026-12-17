"""Pruebas unitarias y headless UI para la pestaña de Servicios y Optimización."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.i18n import get_language, set_language
from pc_assistant.policy import ConfirmationRequiredError, PolicyEngine, RiskLevel
from pc_assistant.services_optimizer import (
    CURATED_SERVICES,
    SYSTEM_TWEAKS,
    PowerPlanInfo,
    ServicesOverviewSnapshot,
    ServiceStatus,
    SystemTweakStatus,
    execute_toggle_service,
    parse_powercfg_list,
    plan_restore_services_backup,
    plan_safe_optimization_profile,
    plan_toggle_service,
)
from pc_assistant.ui.services_tab import ServicesOptimizationTab


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_protected_services_blocked_and_curated_require_confirmation() -> None:
    policy = PolicyEngine(auto_execute_safe=True)

    blocked = plan_toggle_service("WinDefend", disable=True)
    assert blocked.risk_level == RiskLevel.BLOCKED

    plan = plan_toggle_service("DiagTrack", disable=True)
    assert plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    with pytest.raises(ConfirmationRequiredError):
        execute_toggle_service(plan, policy_engine=policy, approved=False)


def test_parse_powercfg_list_supports_spanish_and_english() -> None:
    sample = """
Planes de energía existentes (* Activo)
-----------------------------------
GUID de plan de energía: 381b4222-f694-41f0-9685-ff5bb260df2e  (Equilibrado) *
GUID de plan de energía: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (Alto rendimiento)
"""
    plans = parse_powercfg_list(sample)
    assert len(plans) == 2
    assert plans[0].name == "Equilibrado"
    assert plans[0].active is True
    assert plans[1].name == "Alto rendimiento"
    assert plans[1].active is False


def test_safe_profile_excludes_optional_services_and_restore_reads_backup(tmp_path: Path) -> None:
    services = [
        ServiceStatus(spec=s, installed=True, running=True, start_type="Automatic")
        for s in CURATED_SERVICES
    ]
    tweaks = [
        SystemTweakStatus(spec=t, applied=False, detail="Por defecto de Windows")
        for t in SYSTEM_TWEAKS
    ]
    overview = ServicesOverviewSnapshot(
        services=services,
        tweaks=tweaks,
        power_plans=[PowerPlanInfo("381b4222-f694-41f0-9685-ff5bb260df2e", "Equilibrado", True)],
    )

    safe_plan = plan_safe_optimization_profile(overview)
    assert safe_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert "DiagTrack" in safe_plan.details["services"]
    assert "WSearch" not in safe_plan.details["services"]
    assert "XblAuthManager" not in safe_plan.details["services"]

    backup_file = tmp_path / "services_backup.json"
    backup_file.write_text(
        json.dumps({"services": {"DiagTrack": "Automatic"}, "tweaks": {"windows_tips_ads": {}}}),
        encoding="utf-8",
    )
    restore_plan = plan_restore_services_backup(backup_path=backup_file)
    assert restore_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert len(restore_plan.affected_items) == 2


def test_services_tab_headless_rendering_and_translations() -> None:
    _get_app()
    prev = get_language()
    policy = PolicyEngine(auto_execute_safe=True)
    set_language("es")
    tab = ServicesOptimizationTab(policy=policy)

    try:
        overview = ServicesOverviewSnapshot(
            services=[
                ServiceStatus(spec=CURATED_SERVICES[0], installed=True, running=True, start_type="Automatic"),
                ServiceStatus(spec=CURATED_SERVICES[-1], installed=False, running=False, start_type="No instalado"),
            ],
            tweaks=[SystemTweakStatus(spec=SYSTEM_TWEAKS[1], applied=True, detail="Optimizado")],
            power_plans=[PowerPlanInfo("381b4222-f694-41f0-9685-ff5bb260df2e", "Equilibrado", True)],
        )
        tab.render_overview(overview)

        assert tab.services_table.rowCount() == 2
        assert tab.tweaks_table.rowCount() == 1
        assert "1 activos / 1 detectados" in tab.lbl_services_card.text()
        assert "1 / 1 optimizados" in tab.lbl_tweaks_card.text()
        assert tab.lbl_power_card.text() == "Equilibrado"

        set_language("en")
        tab.apply_translations()
        assert tab.btn_apply_safe.text() == "Apply safe profile (1-click)"
        assert tab.btn_analyze.text() == "Scan services && tweaks"
        assert tab.services_table.horizontalHeaderItem(0).text() == "Service"
        assert tab.services_table.horizontalHeaderItem(1).text() == "Description"
        assert tab.services_table.item(0, 0).text() == "Telemetry (DiagTrack)"
        assert tab.services_table.cellWidget(0, 4).text() == "Disable"
        assert tab.tweaks_table.item(0, 0).text() == "Windows tips & ads"

        set_language("ca")
        tab.apply_translations()
        assert tab.btn_apply_safe.text() == "Aplicar perfil segur (1 clic)"
        assert tab.services_table.horizontalHeaderItem(0).text() == "Servei"
    finally:
        set_language(prev)
        tab.apply_translations()
