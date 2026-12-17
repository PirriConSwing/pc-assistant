"""Pruebas unitarias para i18n (ES/EN) y proveedores ampliados de IA (v0.6)."""

from __future__ import annotations

from pathlib import Path

from pc_assistant.ai.provider import (
    ClaudeProvider,
    GeminiProvider,
    OpenAIProvider,
    build_provider,
)
from pc_assistant.config import Settings, save_ai_settings, save_language_setting
from pc_assistant.i18n import get_language, resolve_language, set_language, tr


def test_i18n_switches_between_es_and_en() -> None:
    prev = get_language()
    try:
        assert resolve_language("es") == "es"
        assert resolve_language("en") == "en"
        assert resolve_language("ca") == "ca"

        set_language("en")
        assert tr("tab_dashboard") == "System Dashboard"
        assert tr("tab_network") == "Network"

        set_language("ca")
        assert tr("tab_dashboard") == "Tauler del Sistema"
        assert tr("tab_network") == "Xarxa"

        set_language("es")
        assert tr("tab_dashboard") == "Panel del Sistema"
        assert tr("tab_network") == "Red"
    finally:
        set_language(prev)


def test_build_provider_supports_all_8_providers() -> None:
    assert isinstance(build_provider(Settings(ai_provider="gemini", gemini_api_key="k")), GeminiProvider)
    assert isinstance(build_provider(Settings(ai_provider="claude", anthropic_api_key="k")), ClaudeProvider)

    for prov in ("openai", "groq", "openrouter", "deepseek", "custom"):
        p = build_provider(Settings(ai_provider=prov))  # type: ignore[arg-type]
        assert isinstance(p, OpenAIProvider)

    ollama = build_provider(Settings(ai_provider="ollama", ai_model="llama3.2"))
    assert isinstance(ollama, OpenAIProvider)
    assert ollama.is_configured() is True
    assert "11434" in ollama.base_url


def test_save_ai_settings_and_language_to_custom_env(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    save_ai_settings(
        provider="groq",
        model="llama-3.3-70b-versatile",
        api_key="gsk_test_123",
        base_url="https://api.groq.com/openai/v1",
        env_path=env_file,
    )
    save_language_setting("ca", env_path=env_file)

    text = env_file.read_text(encoding="utf-8")
    assert "AI_PROVIDER=groq" in text
    assert "AI_MODEL=llama-3.3-70b-versatile" in text
    assert "AI_BASE_URL=https://api.groq.com/openai/v1" in text
    assert "GROQ_API_KEY=gsk_test_123" in text
    assert "APP_LANGUAGE=ca" in text


def test_i18n_key_parity_and_qt_ampersand_escaping() -> None:
    import re
    from pc_assistant.i18n import TRANSLATIONS

    es_keys = set(TRANSLATIONS["es"].keys())
    en_keys = set(TRANSLATIONS["en"].keys())
    ca_keys = set(TRANSLATIONS["ca"].keys())
    assert es_keys == en_keys == ca_keys

    qt_prefixes = ("tab_", "btn_", "net_sub_", "net_scan_", "srv_analyze", "srv_apply_safe", "srv_sub_")
    for lang, mapping in TRANSLATIONS.items():
        for k, val in mapping.items():
            if k.startswith(qt_prefixes):
                unescaped = re.sub(r"&&", "", val)
                assert "&" not in unescaped, f"Unescaped '&' in {lang}.{k}: {val!r}"
