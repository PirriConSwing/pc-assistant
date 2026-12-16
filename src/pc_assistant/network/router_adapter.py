"""Adaptador autenticado extensible para routers domésticos y control seguro de dispositivos."""

from __future__ import annotations

import warnings

import requests
import urllib3

from pc_assistant.network.credentials import (
    DEFAULT_ROUTER_CONFIG_PATH,
    load_router_config,
    load_router_password,
)
from pc_assistant.network.devices import LanDevice, normalize_mac
from pc_assistant.network.monitor import get_active_adapter_info
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel

ROUTER_PROFILES: tuple[str, ...] = (
    "Auto / Genérico HTTP",
    "ZTE (Digi / Movistar)",
    "Huawei",
    "TP-Link",
    "Asus / OpenWrt",
)


class GenericHttpRouterAdapter:
    """Adaptador HTTP modular compatible con paneles web de operadora y extensible."""

    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        profile: str = "Auto / Genérico HTTP",
        session: requests.Session | None = None,
    ) -> None:
        clean_url = url.strip().rstrip("/")
        if clean_url and not clean_url.startswith(("http://", "https://")):
            clean_url = f"http://{clean_url}"
        self.url = clean_url
        self.username = username
        self.password = password
        self.profile = profile
        self._session = session or requests.Session()
        self._connected = False

    def test_connection(self) -> tuple[bool, str]:
        """Comprueba si el panel del router responde en red local."""
        if not self.url:
            self._connected = False
            return False, "URL del router vacía."
        try:
            auth = (self.username, self.password) if self.username else None
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", urllib3.exceptions.InsecureRequestWarning)
                resp = self._session.get(self.url, auth=auth, timeout=4, verify=False)
            self._connected = resp.status_code < 500
            if self._connected:
                return True, f"Router accesible (HTTP {resp.status_code}) con perfil '{self.profile}'."
            return False, f"El router devolvió HTTP {resp.status_code}."
        except requests.RequestException as exc:
            self._connected = False
            return False, f"No se pudo conectar con {self.url}: {exc}"

    def is_connected(self) -> bool:
        return bool(self.url) and self._connected

    def list_devices(self) -> list[LanDevice]:
        """Devuelve dispositivos extra si el firmware expone API JSON (el escáner LAN cubre el resto)."""
        return []

    def set_device_blocked(self, mac: str, blocked: bool) -> tuple[bool, str]:
        """Intenta pausar/bloquear un dispositivo en el router o guía al panel web si el firmware lo exige."""
        norm_mac = normalize_mac(mac)
        action_label = "bloquear/pausar" if blocked else "desbloquear"
        return (
            False,
            f"El perfil '{self.profile}' requiere confirmar '{action_label}' para {norm_mac} "
            "desde el panel web del router. Pulsa 'Abrir panel del router' para aplicarlo.",
        )


def build_configured_router_adapter(
    config_path=DEFAULT_ROUTER_CONFIG_PATH,
) -> GenericHttpRouterAdapter | None:
    """Construye el adaptador del router a partir de Credential Manager si está configurado."""
    cfg = load_router_config(config_path=config_path)
    if cfg is None:
        return None
    password = load_router_password(cfg.username)
    if password is None:
        return None
    return GenericHttpRouterAdapter(
        url=cfg.url,
        username=cfg.username,
        password=password,
        profile=cfg.profile,
    )


def plan_toggle_device_block(
    mac: str,
    block: bool,
    policy_engine: PolicyEngine,
    own_mac: str | None = None,
    gateway_mac: str | None = None,
) -> ActionPlan:
    """Prepara un plan dry-run para bloquear o desbloquear un dispositivo LAN, impidiendo auto-bloqueos."""
    norm_mac = normalize_mac(mac)
    pc_mac = normalize_mac(own_mac) if own_mac else normalize_mac(str(get_active_adapter_info().get("mac_address") or ""))
    gw_mac = normalize_mac(gateway_mac) if gateway_mac else ""

    if block and norm_mac and (norm_mac == pc_mac or (gw_mac and norm_mac == gw_mac)):
        return ActionPlan(
            action_type="block_lan_device",
            risk_level=RiskLevel.BLOCKED,
            summary="Bloqueo impedido por seguridad: no se permite bloquear este PC ni el router principal.",
            affected_items=[norm_mac],
            details={"mac": norm_mac, "block": block},
        )

    verb = "Pausar / bloquear" if block else "Desbloquear"
    return ActionPlan(
        action_type="block_lan_device",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"{verb} dispositivo {norm_mac} en el router",
        affected_items=[norm_mac],
        details={"mac": norm_mac, "block": block},
    )


def execute_toggle_device_block(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    adapter: GenericHttpRouterAdapter | None,
    approved: bool = False,
) -> tuple[bool, str]:
    """Ejecuta el bloqueo/desbloqueo de un dispositivo tras confirmación explícita."""
    policy_engine.authorize(plan, approved=approved)
    if adapter is None:
        return False, "Configura primero el acceso al router en la pestaña Red."
    mac = str(plan.details["mac"])
    block = bool(plan.details["block"])
    return adapter.set_device_blocked(mac, block)
