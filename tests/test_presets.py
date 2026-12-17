"""Tests del motor de presets, generador IA/local y pestaña UI Presets."""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.config import Settings
from pc_assistant.i18n import get_language, set_language
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.presets import (
    BUILTIN_PRESETS,
    OptimizationPreset,
    capture_current_state_as_preset,
    delete_custom_preset,
    duplicate_preset,
    generate_preset_local,
    generate_preset_with_ai,
    list_all_presets,
    plan_apply_preset,
    rename_custom_preset,
    sanitize_preset_dict,
    upsert_custom_preset,
)
from pc_assistant.services_optimizer import (
    CURATED_SERVICES,
    PROTECTED_SERVICES,
    SYSTEM_TWEAKS,
    PowerPlanInfo,
    ServiceStatus,
    ServicesOverviewSnapshot,
    SystemTweakStatus,
)
from pc_assistant.ui.presets_tab import PresetsTab, PresetWizardDialog


def _app() -> QApplication:
    inst = QApplication.instance()
    return inst if isinstance(inst, QApplication) else QApplication([])


def test_builtin_presets_are_valid_and_exclude_protected_services() -> None:
    valid_services = {s.name.lower() for s in CURATED_SERVICES}
    valid_tweaks = {t.key for t in SYSTEM_TWEAKS}
    assert len(BUILTIN_PRESETS) == 4
    for preset in BUILTIN_PRESETS:
        for srv in preset.disable_services:
            assert srv.lower() not in PROTECTED_SERVICES
            assert srv.lower() in valid_services
        for tw in preset.apply_tweaks:
            assert tw in valid_tweaks


def test_custom_presets_crud_and_sanitization(tmp_path: Path) -> None:
    path = tmp_path / "presets.json"
    malicious = sanitize_preset_dict(
        {
            "id": "my preset!",
            "name": "Mi Perfil",
            "disable_services": ["WinDefend", "DiagTrack", "FakeService"],
            "apply_tweaks": ["telemetry_min", "bad_tweak"],
            "power_preference": "invalid_power",
            "gaming_nic": True,
        }
    )
    assert malicious.disable_services == ["DiagTrack"]
    assert malicious.apply_tweaks == ["telemetry_min"]
    assert malicious.power_preference == "keep"

    saved = upsert_custom_preset(malicious, presets_path=path)
    all_presets = list_all_presets(presets_path=path)
    assert len(all_presets) == len(BUILTIN_PRESETS) + 1
    assert any(p.id == saved.id for p in all_presets)

    assert rename_custom_preset(saved.id, "Perfil Renombrado", presets_path=path)
    dup = duplicate_preset(saved, "Copia Perfil", presets_path=path)
    assert dup.id != saved.id
    assert len(list_all_presets(presets_path=path)) == len(BUILTIN_PRESETS) + 2

    assert delete_custom_preset(saved.id, presets_path=path)
    assert len(list_all_presets(presets_path=path)) == len(BUILTIN_PRESETS) + 1


def test_local_generator_adapts_to_answers() -> None:
    gaming_pc = generate_preset_local(
        {
            "usage": "gaming",
            "form_factor": "desktop",
            "uses_xbox": False,
            "uses_search": False,
            "keep_visuals": False,
            "notes": "",
        }
    )
    assert "XblAuthManager" in gaming_pc.disable_services
    assert "WSearch" in gaming_pc.disable_services
    assert "visual_transparency" in gaming_pc.apply_tweaks
    assert gaming_pc.power_preference == "high_performance"
    assert gaming_pc.gaming_nic is True

    work_laptop = generate_preset_local(
        {
            "usage": "work",
            "form_factor": "laptop",
            "uses_xbox": True,
            "uses_search": True,
            "keep_visuals": True,
            "notes": "quiero ahorrar bateria",
        }
    )
    assert "XblAuthManager" not in work_laptop.disable_services
    assert "WSearch" not in work_laptop.disable_services
    assert "visual_transparency" not in work_laptop.apply_tweaks
    assert work_laptop.power_preference == "power_saver"
    assert work_laptop.gaming_nic is False


def test_ai_generator_parses_json_sanitizes_and_falls_back() -> None:
    class _MockProvider:
        def __init__(self, reply: str | None = None, fail: bool = False) -> None:
            self._reply = reply
            self._fail = fail

        def is_configured(self) -> bool:
            return True

        def generate_reply(self, message: str, history: list[tuple[str, str]], toolkit: object) -> str:
            if self._fail:
                raise RuntimeError("network error")
            return self._reply or ""

    payload = json.dumps(
        {
            "name": "IA Valorant",
            "description": "Baja latencia",
            "rationale": "Optimizado para FPS",
            "disable_services": ["WinDefend", "DiagTrack"],
            "apply_tweaks": ["game_bar_dvr", "unknown_tweak"],
            "power_preference": "high_performance",
            "gaming_nic": True,
            "clean_temp": True,
        }
    )
    preset, used_ai = generate_preset_with_ai(
        {"usage": "gaming"},
        settings=Settings(),
        policy=PolicyEngine(),
        provider=_MockProvider(reply=f"```json\n{payload}\n```"),
    )
    assert used_ai is True
    assert preset.name == "IA Valorant"
    assert preset.disable_services == ["DiagTrack"]
    assert preset.apply_tweaks == ["game_bar_dvr"]

    fb_preset, fb_used_ai = generate_preset_with_ai(
        {"usage": "work"},
        settings=Settings(),
        policy=PolicyEngine(),
        provider=_MockProvider(fail=True),
    )
    assert fb_used_ai is False
    assert isinstance(fb_preset, OptimizationPreset)


def test_plan_apply_preset_requires_confirmation() -> None:
    overview = ServicesOverviewSnapshot(
        services=[ServiceStatus(spec=CURATED_SERVICES[0], installed=True, running=True, start_type="Automatic")],
        tweaks=[SystemTweakStatus(spec=SYSTEM_TWEAKS[0], applied=False, detail="Por defecto")],
        power_plans=[PowerPlanInfo("11111111-1111-1111-1111-111111111111", "Equilibrado", True)],
    )
    preset = OptimizationPreset(
        id="p1",
        name="Test Preset",
        description="Desc",
        disable_services=["DiagTrack"],
        apply_tweaks=["telemetry_min"],
        power_preference="balanced",
        gaming_nic=False,
        clean_temp=False,
    )
    plan = plan_apply_preset(preset, overview=overview)
    assert plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert plan.details["services"] == ["DiagTrack"]
    assert plan.details["tweaks"] == ["telemetry_min"]


def test_capture_current_state_as_preset_reads_active_settings() -> None:
    overview = ServicesOverviewSnapshot(
        services=[
            ServiceStatus(spec=CURATED_SERVICES[0], installed=True, running=False, start_type="Disabled"),
            ServiceStatus(spec=CURATED_SERVICES[1], installed=True, running=True, start_type="Automatic"),
        ],
        tweaks=[
            SystemTweakStatus(spec=SYSTEM_TWEAKS[0], applied=True, detail="Optimizado"),
            SystemTweakStatus(spec=SYSTEM_TWEAKS[1], applied=False, detail="Por defecto"),
        ],
        power_plans=[
            PowerPlanInfo("11111111-1111-1111-1111-111111111111", "Equilibrado", False),
            PowerPlanInfo("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c", "Alto rendimiento", True),
        ],
    )
    captured = capture_current_state_as_preset(overview=overview, name="Mi Config Activa")
    assert captured.name == "Mi Config Activa"
    assert captured.disable_services == [CURATED_SERVICES[0].name]
    assert captured.apply_tweaks == [SYSTEM_TWEAKS[0].key]
    assert captured.power_preference == "high_performance"


def test_presets_tab_and_wizard_render_all_languages(tmp_path: Path) -> None:
    _app()
    prev = get_language()
    try:
        for lang in ("es", "en", "ca"):
            set_language(lang)
            tab = PresetsTab(
                policy=PolicyEngine(True),
                settings=Settings(app_language=lang),
                presets_path=tmp_path / f"presets_{lang}.json",
            )
            tab.apply_translations()
            assert hasattr(tab, "btn_capture_current")
            dlg = PresetWizardDialog(settings=Settings(app_language=lang), policy=PolicyEngine(True), wizard=True)
            assert dlg.stack.count() == 2
            assert hasattr(dlg, "btn_skip_manual")
            tab.deleteLater()
            dlg.deleteLater()
    finally:
        set_language(prev)
