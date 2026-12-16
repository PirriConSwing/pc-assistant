"""Configuración centralizada de pc-assistant con respaldo automático en %APPDATA% si la carpeta es solo lectura."""

import os
from pathlib import Path
import sys
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def get_app_dir() -> Path:
    """Devuelve el directorio base de la app (junto al .exe en modo standalone o CWD en dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def _is_dir_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".pc_assistant_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def get_writable_data_dir() -> Path:
    """Usa la carpeta de la app si tiene permisos de escritura; si no, usa %APPDATA%\\PC-Assistant."""
    app_dir = get_app_dir()
    if _is_dir_writable(app_dir):
        return app_dir
    appdata = Path(os.environ.get("APPDATA", str(Path.home())))
    fallback = appdata / "PC-Assistant"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def resolve_env_file() -> Path:
    """Resuelve el archivo .env activo priorizando la carpeta escribible."""
    writable_env = get_writable_data_dir() / ".env"
    if writable_env.exists():
        return writable_env
    app_env = get_app_dir() / ".env"
    if app_env.exists():
        return app_env
    return writable_env


class Settings(BaseSettings):
    """Ajustes cargados desde variables de entorno o archivo .env."""

    model_config = SettingsConfigDict(
        env_file=str(resolve_env_file()),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Idioma y tema visual
    app_language: Literal["auto", "es", "en", "ca"] = "auto"
    app_theme: str = "purple_orange"

    # Proveedor de IA (multi-proveedor, Gemini por defecto)
    ai_provider: Literal[
        "gemini",
        "openai",
        "claude",
        "groq",
        "openrouter",
        "deepseek",
        "ollama",
        "custom",
    ] = "gemini"
    ai_model: str = "gemini-3.5-flash-lite"
    ai_base_url: str = ""

    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    deepseek_api_key: str = ""
    custom_api_key: str = ""

    # Umbrales de alerta (%)
    cpu_alert_threshold: float = 85.0
    ram_alert_threshold: float = 85.0
    disk_alert_threshold: float = 90.0

    # Política de limpieza automática segura
    auto_clean_safe_temp: bool = True
    safe_temp_min_age_hours: int = 24


def get_settings() -> Settings:
    """Devuelve una instancia de configuración actualizada."""
    return Settings(_env_file=str(resolve_env_file()))


def _update_env_file(updates: dict[str, str], env_path: Path | None = None) -> Path:
    target = env_path or (get_writable_data_dir() / ".env")
    lines: list[str] = []
    if target.exists():
        lines = target.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        k, _ = line.split("=", 1)
        k_clean = k.strip()
        if k_clean in updates:
            new_lines.append(f"{k_clean}={updates[k_clean]}")
            seen.add(k_clean)
        else:
            new_lines.append(line)

    for k_clean, val in updates.items():
        if k_clean not in seen:
            new_lines.append(f"{k_clean}={val}")

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return target


def save_ai_settings(
    provider: str,
    model: str,
    api_key: str,
    base_url: str = "",
    env_path: Path | None = None,
) -> Path:
    """Actualiza proveedor, modelo, Base URL y clave API en .env de forma segura."""
    clean_provider = provider.strip().lower()
    key_name_map = {
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "claude": "ANTHROPIC_API_KEY",
        "groq": "GROQ_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY",
        "custom": "CUSTOM_API_KEY",
    }

    updates: dict[str, str] = {
        "AI_PROVIDER": clean_provider,
        "AI_MODEL": model.strip(),
        "AI_BASE_URL": base_url.strip(),
    }
    key_var = key_name_map.get(clean_provider)
    if key_var is not None:
        updates[key_var] = api_key.strip()

    return _update_env_file(updates, env_path=env_path)


def save_language_setting(language: str, env_path: Path | None = None) -> Path:
    """Guarda el idioma seleccionado ('auto', 'es', 'en', 'ca') en .env."""
    clean = language.strip().lower()
    if clean not in {"auto", "es", "en", "ca"}:
        clean = "auto"
    return _update_env_file({"APP_LANGUAGE": clean}, env_path=env_path)


def save_theme_setting(theme_key: str, env_path: Path | None = None) -> Path:
    """Guarda el tema visual seleccionado en .env."""
    clean = theme_key.strip() or "purple_orange"
    return _update_env_file({"APP_THEME": clean}, env_path=env_path)
