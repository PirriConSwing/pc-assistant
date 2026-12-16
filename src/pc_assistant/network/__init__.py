"""Paquete de gestión, diagnóstico y optimización de red para pc-assistant (v0.3a/v0.3b)."""

from pc_assistant.network.credentials import (
    RouterConfig,
    delete_router_credentials,
    has_router_credentials,
    load_router_config,
    load_router_password,
    save_router_credentials,
)
from pc_assistant.network.devices import LanDevice, RouterAdapter, scan_lan_devices
from pc_assistant.network.monitor import (
    NetworkSnapshot,
    SpeedTestResult,
    WifiScanResult,
    collect_network_snapshot,
    run_speedtest,
    scan_wifi_channels,
)
from pc_assistant.network.optimizer import (
    DnsBenchmarkEntry,
    benchmark_dns,
    flush_dns,
)
from pc_assistant.network.router_adapter import (
    ROUTER_PROFILES,
    GenericHttpRouterAdapter,
    build_configured_router_adapter,
    execute_toggle_device_block,
    plan_toggle_device_block,
)

__all__ = [
    "DnsBenchmarkEntry",
    "GenericHttpRouterAdapter",
    "LanDevice",
    "ROUTER_PROFILES",
    "RouterAdapter",
    "RouterConfig",
    "NetworkSnapshot",
    "SpeedTestResult",
    "WifiScanResult",
    "benchmark_dns",
    "build_configured_router_adapter",
    "collect_network_snapshot",
    "delete_router_credentials",
    "execute_toggle_device_block",
    "flush_dns",
    "has_router_credentials",
    "load_router_config",
    "load_router_password",
    "plan_toggle_device_block",
    "run_speedtest",
    "save_router_credentials",
    "scan_lan_devices",
    "scan_wifi_channels",
]
