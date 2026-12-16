"""Pruebas unitarias para el motor híbrido de IA, herramientas y adaptador multi-proveedor."""

from pathlib import Path

from pc_assistant.ai.engine import HybridAssistantEngine
from pc_assistant.ai.provider import GeminiProvider, UnconfiguredProvider, build_provider
from pc_assistant.ai.tools import AssistantToolkit
from pc_assistant.config import Settings
from pc_assistant.policy import PolicyEngine, RiskLevel


class FakeAIProvider:
    """Proveedor simulado para probar el flujo completo con tool calling y confirmación."""

    def __init__(self, trigger_organize_dir: Path | None = None) -> None:
        self._trigger_organize_dir = trigger_organize_dir

    def is_configured(self) -> bool:
        return True

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str:
        status = toolkit.get_system_status(top_n=2)
        if self._trigger_organize_dir is not None:
            plan_msg = toolkit.propose_organize_folder(str(self._trigger_organize_dir))
            return f"Diagnóstico listo. {plan_msg}"
        return f"Diagnóstico basado en métricas reales:\n{status}"


def test_build_provider_selects_gemini_by_default() -> None:
    provider = build_provider(Settings(ai_provider="gemini", gemini_api_key="test-key"))
    assert isinstance(provider, GeminiProvider)
    assert provider.is_configured() is True

    unconfigured = build_provider(Settings(ai_provider="openai"))
    assert isinstance(unconfigured, UnconfiguredProvider)
    assert unconfigured.is_configured() is False


def test_hybrid_engine_falls_back_gracefully_without_api_key() -> None:
    settings = Settings(ai_provider="gemini", gemini_api_key="")
    engine = HybridAssistantEngine(settings=settings, policy=PolicyEngine(auto_execute_safe=True))

    assert engine.is_ai_ready() is False
    res_status = engine.ask("estado")
    assert "CPU:" in res_status.text

    res_free = engine.ask("¿por qué va lento mi ordenador?")
    assert "GEMINI_API_KEY" in res_free.text


def test_hybrid_engine_with_provider_calls_tools_and_preserves_confirmation(tmp_path: Path) -> None:
    sample = tmp_path / "captura.png"
    sample.write_bytes(b"png")

    settings = Settings(ai_provider="gemini", gemini_api_key="fake")
    policy = PolicyEngine(auto_execute_safe=True)
    provider = FakeAIProvider(trigger_organize_dir=tmp_path)
    engine = HybridAssistantEngine(settings=settings, policy=policy, provider=provider)

    res = engine.ask("organiza mis archivos por favor")
    assert "Diagnóstico listo" in res.text
    assert res.pending_plan is not None
    assert res.pending_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    # El archivo NO se movió hasta confirmación explícita
    assert sample.exists()
    assert len(engine.history) == 2
