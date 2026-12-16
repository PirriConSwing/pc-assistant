"""Almacén seguro de credenciales del router usando Windows Credential Manager (keyring)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import keyring
from keyring.errors import PasswordDeleteError

from pc_assistant.config import get_writable_data_dir

SERVICE_NAME = "pc-assistant-router"
DEFAULT_ROUTER_CONFIG_PATH = get_writable_data_dir() / "data" / "router_config.json"


@dataclass(slots=True)
class RouterConfig:
    """Metadatos no sensibles del router (la contraseña vive solo en keyring)."""

    url: str
    profile: str
    username: str


def save_router_credentials(
    url: str,
    profile: str,
    username: str,
    password: str,
    config_path: Path = DEFAULT_ROUTER_CONFIG_PATH,
) -> RouterConfig:
    """Guarda URL/perfil/usuario en JSON y la contraseña exclusivamente en Windows Credential Manager."""
    clean_url = url.strip().rstrip("/")
    if clean_url and not clean_url.startswith(("http://", "https://")):
        clean_url = f"http://{clean_url}"
    clean_user = username.strip() or "admin"
    clean_profile = profile.strip() or "Auto / Genérico HTTP"

    keyring.set_password(SERVICE_NAME, clean_user, password)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"url": clean_url, "profile": clean_profile, "username": clean_user}
    config_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return RouterConfig(url=clean_url, profile=clean_profile, username=clean_user)


def load_router_config(config_path: Path = DEFAULT_ROUTER_CONFIG_PATH) -> RouterConfig | None:
    """Carga los metadatos del router si existen."""
    if not config_path.exists():
        return None
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("url"):
            return None
        return RouterConfig(
            url=str(data["url"]),
            profile=str(data.get("profile") or "Auto / Genérico HTTP"),
            username=str(data.get("username") or "admin"),
        )
    except (OSError, json.JSONDecodeError):
        return None


def load_router_password(username: str) -> str | None:
    """Lee la contraseña del router desde Windows Credential Manager."""
    if not username.strip():
        return None
    return keyring.get_password(SERVICE_NAME, username.strip())


def has_router_credentials(config_path: Path = DEFAULT_ROUTER_CONFIG_PATH) -> bool:
    """Indica si hay configuración y contraseña guardadas en Credential Manager."""
    cfg = load_router_config(config_path=config_path)
    if cfg is None:
        return False
    return load_router_password(cfg.username) is not None


def delete_router_credentials(config_path: Path = DEFAULT_ROUTER_CONFIG_PATH) -> None:
    """Elimina la contraseña de Credential Manager y borra la configuración local del router."""
    cfg = load_router_config(config_path=config_path)
    if cfg is not None:
        try:
            keyring.delete_password(SERVICE_NAME, cfg.username)
        except PasswordDeleteError:
            pass
    if config_path.exists():
        try:
            config_path.unlink()
        except OSError:
            pass
