"""Pruebas unitarias y headless UI para el gestor de red (v0.3a)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.network.devices import (
    LanDevice,
    load_device_aliases,
    lookup_vendor,
    save_device_alias,
)
from pc_assistant.network.monitor import (
    NetProcessUsage,
    NetworkSnapshot,
    PingStats,
    WifiScanResult,
    diagnose_bottleneck,
    parse_netsh_wlan_output,
)
from pc_assistant.network.optimizer import (
    DnsBenchmarkEntry,
    _encode_powershell_command,
    build_nic_property_commands,
    execute_nic_gaming_optimization,
    plan_change_dns,
    plan_nic_gaming_optimization,
    plan_restore_network_backup,
)
from pc_assistant.policy import ConfirmationRequiredError, PolicyEngine, RiskLevel
from pc_assistant.ui.network_tab import NetworkTab


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_parse_netsh_wlan_handles_powered_off_and_spanish_output() -> None:
    off_res = parse_netsh_wlan_output(
        "Nombre de interfaz : Wi-Fi\nLa interfaz de la red de área local inalámbrica está apagada."
    )
    assert off_res.available is False
    assert "Wi-Fi apagado" in off_res.message

    sample_es = """
SSID 1 : MiFibra_24G
    BSSID 1                 : aa:bb:cc:dd:ee:01
         Señal              : 88%
         Canal              : 1
SSID 2 : Vecino_5G
    BSSID 1                 : aa:bb:cc:dd:ee:02
         Señal              : 62%
         Canal              : 36
"""
    parsed = parse_netsh_wlan_output(sample_es)
    assert parsed.available is True
    assert len(parsed.networks) == 2
    assert parsed.recommended_24ghz in (6, 11)
    assert parsed.recommended_5ghz is not None


def test_diagnose_bottleneck_distinguishes_lan_and_isp() -> None:
    from pc_assistant.i18n import get_language, set_language

    prev = get_language()
    set_language("es")
    try:
        lan_issue = diagnose_bottleneck(
            PingStats("192.168.1.1", avg_ms=42.0, jitter_ms=12.0, packet_loss_pct=0.0, reachable=True),
            PingStats("1.1.1.1", avg_ms=60.0, jitter_ms=10.0, packet_loss_pct=0.0, reachable=True),
        )
        assert "LAN local" in lan_issue

        isp_issue = diagnose_bottleneck(
            PingStats("192.168.1.1", avg_ms=1.0, jitter_ms=0.2, packet_loss_pct=0.0, reachable=True),
            PingStats("1.1.1.1", avg_ms=95.0, jitter_ms=15.0, packet_loss_pct=0.0, reachable=True),
        )
        assert "ISP" in isp_issue
    finally:
        set_language(prev)


def test_device_aliases_persistence_and_vendor_lookup(tmp_path: Path) -> None:
    store = tmp_path / "devices.json"
    save_device_alias("8c-04-ba-99-5e-74", "Mi PC Gaming", store_path=store)
    loaded = load_device_aliases(store_path=store)

    assert "8C:04:BA:99:5E:74" in loaded
    assert loaded["8C:04:BA:99:5E:74"]["alias"] == "Mi PC Gaming"
    assert lookup_vendor("8c-04-ba-99-5e-74") == "Dell"


def test_nic_gaming_plan_requires_confirmation_and_backup_restore_plan(tmp_path: Path) -> None:
    policy = PolicyEngine(auto_execute_safe=True)
    plan = plan_nic_gaming_optimization(
        adapter_name="Ethernet",
        current_props={
            "EnableGreenEthernet": "Enabled",
            "PowerSavingMode": "Enabled",
            "*EEE": "Disabled",
        },
    )
    assert plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert len(plan.affected_items) == 2
    assert any("Green Ethernet" in item for item in plan.affected_items)

    sample_cmd = "Set-NetAdapterAdvancedProperty -Name 'Ethernet' -RegistryKeyword 'PowerSavingMode' -DisplayValue 'Disabled'"
    encoded = _encode_powershell_command(sample_cmd)
    import base64

    assert base64.b64decode(encoded).decode("utf-16-le") == sample_cmd

    with pytest.raises(ConfirmationRequiredError):
        execute_nic_gaming_optimization(plan, policy_engine=policy, approved=False)

    dns_plan = plan_change_dns("1.1.1.1", "1.0.0.1", adapter_name="Ethernet")
    assert dns_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION

    backup_file = tmp_path / "network_backup.json"
    backup_file.write_text(
        json.dumps({"nic_gaming": {"adapter_name": "Ethernet", "previous_props": {"PowerSavingMode": "Enabled"}}}),
        encoding="utf-8",
    )
    restore_plan = plan_restore_network_backup(backup_path=backup_file)
    assert restore_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert len(restore_plan.affected_items) == 1


def test_network_tab_headless_rendering() -> None:
    _get_app()
    tab = NetworkTab(policy=PolicyEngine(auto_execute_safe=True))

    snap = NetworkSnapshot(
        adapter_name="Ethernet",
        adapter_description="Killer E2500",
        link_speed="1 Gbps",
        local_ip="192.168.1.137",
        gateway_ip="192.168.1.1",
        dns_servers=["1.1.1.1"],
        download_mbps=12.4,
        upload_mbps=3.1,
        router_ping=PingStats("192.168.1.1", avg_ms=1.0, jitter_ms=0.2, packet_loss_pct=0.0, reachable=True),
        internet_ping=PingStats("1.1.1.1", avg_ms=14.0, jitter_ms=1.1, packet_loss_pct=0.0, reachable=True),
        bottleneck_diagnosis="Conexión estable.",
        top_network_processes=[NetProcessUsage(123, "chrome.exe", 18)],
    )
    tab.network_loader.start("Analizando...")
    assert tab.network_loader.isHidden() is False
    tab.apply_snapshot(snap)
    assert tab.network_loader.isHidden() is True
    assert "12.40 Mbps" in tab.lbl_down.text()
    assert tab.net_proc_table.rowCount() == 1

    tab.network_loader.start("Escaneando LAN...")
    tab.render_devices(
        [
            LanDevice(ip="192.168.1.1", mac="AA:BB:CC:DD:EE:01", vendor="ZTE", alias="Router", is_gateway=True),
            LanDevice(ip="192.168.1.42", mac="AA:BB:CC:DD:EE:02", vendor="Apple", is_new=True),
        ]
    )
    assert tab.network_loader.isHidden() is True
    assert tab.devices_table.rowCount() == 2
    assert "Nuevo" in tab.devices_table.item(1, 4).text()

    tab.network_loader.start("Analizando Wi-Fi...")
    tab.render_wifi_and_dns(
        WifiScanResult(available=False, message="Wi-Fi apagado."),
        [DnsBenchmarkEntry("Cloudflare", "1.1.1.1", "1.0.0.1", 9.5)],
    )
    assert tab.network_loader.isHidden() is True
    assert tab.dns_table.rowCount() == 1
    assert "Wi-Fi apagado" in tab.lbl_wifi_summary.text()
    assert bool(tab.btn_gaming_nic.toolTip())
    assert tab.btn_gaming_nic.text() == "Optimizar tarjeta de red (Gaming)"
    assert "Killer" not in tab.btn_gaming_nic.text()
    assert tab.adapter_combo.count() >= 1
    assert bool(tab.btn_speedtest.toolTip())
    assert bool(tab.btn_restore.toolTip())
    assert tab.net_proc_table.horizontalHeader().stretchLastSection() is False
    assert tab.devices_table.horizontalHeader().stretchLastSection() is False
    assert tab.dns_table.horizontalHeader().stretchLastSection() is False


def test_build_nic_property_commands_uses_registry_value_no_restart_and_single_restart() -> None:
    cmds = build_nic_property_commands(
        "Ethernet",
        {"EnableGreenEthernet": "Disabled", "PowerSavingMode": "Disabled"},
    )
    assert len(cmds) == 3
    assert "-RegistryKeyword 'EnableGreenEthernet' -RegistryValue '0' -NoRestart" in cmds[0]
    assert "-RegistryKeyword 'PowerSavingMode' -RegistryValue '0' -NoRestart" in cmds[1]
    assert cmds[2] == "Restart-NetAdapter -Name 'Ethernet'"


def test_network_sparkline_samples_and_visibility_timer() -> None:
    _get_app()
    tab = NetworkTab(policy=PolicyEngine(True))
    assert tab._live_net_timer.isActive() is False

    for i in range(45):
        tab.sparkline.push_sample(float(i), float(i) * 0.5)

    assert len(tab.sparkline._down_samples) == 40
    assert tab.sparkline._peak_mbps == 44.0

    tab.show()
    assert tab._live_net_timer.isActive() is True
    tab.hide()
    assert tab._live_net_timer.isActive() is False

    from pc_assistant.i18n import get_language, set_language

    prev = get_language()
    try:
        set_language("en")
        tab.apply_translations()
        assert tab.btn_config_router.text() in ("Configure router", "Router configured ✓")
        assert tab.lbl_adapter_meta.text().startswith("Adapter:")
    finally:
        set_language(prev)
        tab.apply_translations()
    tab.shutdown_workers()
