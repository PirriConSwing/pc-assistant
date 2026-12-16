"""Configuración centralizada de pc-assistant."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes cargados desde variables de entorno o archivo .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Proveedor de IA (multi-proveedor, Gemini por defecto)
    ai_provider: Literal["gemini", "openai", "claude"] = "gemini"
    ai_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # Umbrales de alerta (%)
    cpu_alert_threshold: float = 85.0
    ram_alert_threshold: float = 85.0
    disk_alert_threshold: float = 90.0

    # Política de limpieza automática segura
    auto_clean_safe_temp: bool = True
    safe_temp_min_age_hours: int = 24


def get_settings() -> Settings:
    """Devuelve una instancia de configuración actualizada."""
    return Settings()
