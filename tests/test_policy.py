"""Pruebas unitarias para el motor de políticas de seguridad."""

import pytest

from pc_assistant.policy import (
    ActionBlockedError,
    ActionPlan,
    ConfirmationRequiredError,
    PolicyEngine,
    RiskLevel,
)


def test_classify_known_and_unknown_actions() -> None:
    engine = PolicyEngine()
    assert engine.classify_action("read_metrics") == RiskLevel.READ_ONLY
    assert engine.classify_action("clean_safe_temp") == RiskLevel.SAFE_AUTO
    assert engine.classify_action("kill_process") == RiskLevel.REQUIRE_CONFIRMATION
    assert engine.classify_action("unknown_future_action") == RiskLevel.REQUIRE_CONFIRMATION


def test_safe_auto_allows_without_confirmation_when_enabled() -> None:
    engine = PolicyEngine(auto_execute_safe=True)
    plan = ActionPlan(
        action_type="clean_safe_temp",
        risk_level=RiskLevel.SAFE_AUTO,
        summary="Limpiar temporales seguros",
    )
    engine.authorize(plan, approved=False)


def test_safe_auto_requires_confirmation_when_disabled() -> None:
    engine = PolicyEngine(auto_execute_safe=False)
    plan = ActionPlan(
        action_type="clean_safe_temp",
        risk_level=RiskLevel.SAFE_AUTO,
        summary="Limpiar temporales seguros",
    )
    with pytest.raises(ConfirmationRequiredError):
        engine.authorize(plan, approved=False)
    engine.authorize(plan, approved=True)


def test_risky_action_requires_explicit_approval() -> None:
    engine = PolicyEngine(auto_execute_safe=True)
    plan = ActionPlan(
        action_type="organize_files",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary="Organizar descargas",
    )
    with pytest.raises(ConfirmationRequiredError):
        engine.authorize(plan, approved=False)
    engine.authorize(plan, approved=True)


def test_blocked_action_always_raises() -> None:
    engine = PolicyEngine(auto_execute_safe=True)
    plan = ActionPlan(
        action_type="kill_process",
        risk_level=RiskLevel.BLOCKED,
        summary="No terminar lsass.exe",
    )
    with pytest.raises(ActionBlockedError):
        engine.authorize(plan, approved=True)


def test_protected_process_detection() -> None:
    engine = PolicyEngine()
    assert engine.is_protected_process("lsass.exe") is True
    assert engine.is_protected_process("EXPLORER.EXE") is True
    assert engine.is_protected_process("ThrottleStop.exe") is True
    assert engine.is_protected_process("XtuService.exe") is True
    assert engine.is_protected_process("MSIAfterburner.exe") is True
    assert engine.is_protected_process("notepad.exe") is False
