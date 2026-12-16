"""Pruebas unitarias para credenciales seguras (keyring) y adaptador del router (v0.3b)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pc_assistant.network import credentials
from pc_assistant.network.router_adapter import (
    GenericHttpRouterAdapter,
    execute_toggle_device_block,
    plan_toggle_device_block,
)
from pc_assistant.policy import ConfirmationRequiredError, PolicyEngine, RiskLevel


def test_router_credentials_stored_only_in_keyring_not_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vault: dict[tuple[str, str], str] = {}

    def fake_set(service: str, user: str, pw: str) -> None:
        vault[(service, user)] = pw

    def fake_get(service: str, user: str) -> str | None:
        return vault.get((service, user))

    def fake_delete(service: str, user: str) -> None:
        vault.pop((service, user), None)

    monkeypatch.setattr(credentials.keyring, "set_password", fake_set)
    monkeypatch.setattr(credentials.keyring, "get_password", fake_get)
    monkeypatch.setattr(credentials.keyring, "delete_password", fake_delete)

    cfg_path = tmp_path / "router_config.json"
    saved = credentials.save_router_credentials(
        url="192.168.1.1",
        profile="ZTE (Digi / Movistar)",
        username="admin",
        password="super-secret-password",
        config_path=cfg_path,
    )

    assert saved.url == "http://192.168.1.1"
    assert credentials.has_router_credentials(config_path=cfg_path) is True
    assert credentials.load_router_password("admin") == "super-secret-password"

    # El JSON jamás debe contener la contraseña en texto plano
    raw_json = cfg_path.read_text(encoding="utf-8")
    assert "super-secret-password" not in raw_json

    credentials.delete_router_credentials(config_path=cfg_path)
    assert credentials.has_router_credentials(config_path=cfg_path) is False
    assert not cfg_path.exists()


def test_plan_toggle_device_block_prevents_self_and_gateway_lockout() -> None:
    policy = PolicyEngine(auto_execute_safe=True)

    own_plan = plan_toggle_device_block(
        mac="8c-04-ba-99-5e-74",
        block=True,
        policy_engine=policy,
        own_mac="8C:04:BA:99:5E:74",
        gateway_mac="AA:BB:CC:DD:EE:01",
    )
    assert own_plan.risk_level == RiskLevel.BLOCKED

    gw_plan = plan_toggle_device_block(
        mac="aa:bb:cc:dd:ee:01",
        block=True,
        policy_engine=policy,
        own_mac="8C:04:BA:99:5E:74",
        gateway_mac="AA:BB:CC:DD:EE:01",
    )
    assert gw_plan.risk_level == RiskLevel.BLOCKED

    other_plan = plan_toggle_device_block(
        mac="11:22:33:44:55:66",
        block=True,
        policy_engine=policy,
        own_mac="8C:04:BA:99:5E:74",
        gateway_mac="AA:BB:CC:DD:EE:01",
    )
    assert other_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION

    with pytest.raises(ConfirmationRequiredError):
        execute_toggle_device_block(other_plan, policy_engine=policy, adapter=None, approved=False)


def test_generic_router_adapter_test_connection_with_mocked_session() -> None:
    mock_session = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_session.get.return_value = mock_resp

    adapter = GenericHttpRouterAdapter(
        url="http://192.168.1.1",
        username="admin",
        password="pw",
        profile="ZTE (Digi / Movistar)",
        session=mock_session,
    )
    ok, msg = adapter.test_connection()
    assert ok is True
    assert adapter.is_connected() is True
    assert "HTTP 200" in msg
