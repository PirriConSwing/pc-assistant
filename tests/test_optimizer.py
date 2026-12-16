"""Pruebas unitarias para optimizador de software y toggle de inicio de Windows."""

from pc_assistant.actions import plan_toggle_startup_app
from pc_assistant.optimizer import analyze_software_optimization
from pc_assistant.policy import PolicyEngine, RiskLevel


def test_plan_toggle_startup_blocks_protected_and_confirms_regular() -> None:
    policy = PolicyEngine(auto_execute_safe=True)

    blocked = plan_toggle_startup_app("ThrottleStop", enable=False, policy_engine=policy)
    assert blocked.risk_level == RiskLevel.BLOCKED

    normal = plan_toggle_startup_app("Discord", enable=False, policy_engine=policy)
    assert normal.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert normal.details["enable"] is False


def test_analyze_software_optimization_returns_actionable_advice() -> None:
    advice_chrome = analyze_software_optimization(focus_app="chrome")
    assert "Google Chrome" in advice_chrome
    assert "Alternativas más ligeras" in advice_chrome

    advice_discord = analyze_software_optimization(focus_app="discord")
    assert "Discord" in advice_discord
    assert "Vesktop" in advice_discord

    advice_none = analyze_software_optimization(focus_app=None)
    assert "Estado actual:" in advice_none
