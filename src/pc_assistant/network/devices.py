"""Descubrimiento de dispositivos en LAN, alias editables e interfaz RouterAdapter."""

from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pc_assistant.config import get_writable_data_dir
from pc_assistant.network.monitor import CREATE_NO_WINDOW, _run_powershell_json, get_active_adapter_info

DEFAULT_DEVICES_STORE = get_writable_data_dir() / "data" / "network_devices.json"

# Prefijos OUI comunes para identificar fabricantes sin depender de Internet
OUI_VENDORS: dict[str, str] = {
    "8C:04:BA": "Dell",
    "D4:BE:D9": "Dell",
    "00:1A:2B": "Apple",
    "F0:18:98": "Apple",
    "AC:BC:32": "Apple",
    "3C:22:FB": "Apple",
    "D8:BB:C1": "Samsung",
    "50:C8:E5": "Samsung",
    "94:B8:6D": "Intel",
    "DC:A6:32": "Raspberry Pi",
    "B8:27:EB": "Raspberry Pi",
    "24:0A:C4": "Espressif (IoT)",
    "A4:CF:12": "Espressif (IoT)",
    "50:C7:BF": "TP-Link",
    "B0:95:75": "TP-Link",
    "48:57:02": "Huawei",
    "00:25:9E": "Huawei",
    "78:96:82": "ZTE",
    "28:6C:07": "Xiaomi",
    "64:CC:2E": "Xiaomi",
    "70:48:0F": "Apple",
    "FC:F1:36": "Samsung",
    "00:0C:29": "VMware",
    "00:15:5D": "Hyper-V",
    "2C:F0:5D": "Micro-Star (MSI)",
    "04:D4:C4": "ASUSTek",
    "7C:10:C9": "ASUSTek",
    "00:E0:4C": "Realtek",
    "9C:B6:D0": "Killer / Rivet",
}


@dataclass(slots=True)
class LanDevice:
    """Dispositivo detectado en la red local."""

    ip: str
    mac: str
    vendor: str = "Desconocido"
    hostname: str = ""
    alias: str = ""
    is_new: bool = False
    is_gateway: bool = False
    is_this_pc: bool = False
    blocked: bool = False


class RouterAdapter(Protocol):
    """Contrato extensible para conectar adaptadores de router en v0.3b."""

    def is_connected(self) -> bool: ...

    def list_devices(self) -> list[LanDevice]: ...

    def set_device_blocked(self, mac: str, blocked: bool) -> bool: ...


def normalize_mac(mac: str) -> str:
    cleaned = mac.strip().replace("-", ":").upper()
    return cleaned


def lookup_vendor(mac: str) -> str:
    prefix = normalize_mac(mac)[:8]
    return OUI_VENDORS.get(prefix, "Desconocido")


def load_device_aliases(store_path: Path = DEFAULT_DEVICES_STORE) -> dict[str, dict[str, object]]:
    """Carga alias y dispositivos conocidos desde JSON local."""
    if not store_path.exists():
        return {}
    try:
        data = json.loads(store_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_device_alias(
    mac: str,
    alias: str,
    store_path: Path = DEFAULT_DEVICES_STORE,
) -> None:
    """Guarda o actualiza el alias legible de un dispositivo por su MAC."""
    store_path.parent.mkdir(parents=True, exist_ok=True)
    known = load_device_aliases(store_path)
    norm_mac = normalize_mac(mac)
    entry = known.get(norm_mac, {})
    entry["alias"] = alias.strip()
    entry["known"] = True
    known[norm_mac] = entry
    store_path.write_text(json.dumps(known, indent=2, ensure_ascii=False), encoding="utf-8")


def _ping_one(ip_str: str) -> None:
    try:
        subprocess.run(
            ["ping", "-n", "1", "-w", "180", ip_str],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.0,
            creationflags=CREATE_NO_WINDOW,
        )
    except (subprocess.SubprocessError, OSError):
        pass


def _resolve_hostname(ip_str: str) -> str:
    try:
        host, _, _ = socket.gethostbyaddr(ip_str)
        return host
    except (OSError, socket.herror):
        return ""


def _read_arp_neighbors() -> list[tuple[str, str]]:
    """Lee vecinos IPv4 activos con Get-NetNeighbor JSON (sin depender del idioma de arp -a)."""
    script = (
        "$n = Get-NetNeighbor -AddressFamily IPv4 -ErrorAction SilentlyContinue | "
        "Where-Object { $_.State -in @('Reachable','Stale','Delay','Probe','Permanent') -and $_.LinkLayerAddress -and $_.LinkLayerAddress -ne '00-00-00-00-00-00' -and $_.LinkLayerAddress -ne 'FF-FF-FF-FF-FF-FF' }; "
        "if (-not $n) { '[]' } else { @($n | Select-Object IPAddress, LinkLayerAddress) | ConvertTo-Json -Compress }"
    )
    data = _run_powershell_json(script, timeout=8)
    rows: list[tuple[str, str]] = []
    if isinstance(data, dict):
        data = [data]
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            ip = str(item.get("IPAddress") or "").strip()
            mac = normalize_mac(str(item.get("LinkLayerAddress") or ""))
            if not ip or not mac or ip.startswith("224.") or ip.startswith("239.") or ip.endswith(".255"):
                continue
            rows.append((ip, mac))
    return rows


def scan_lan_devices(
    active_sweep: bool = True,
    store_path: Path = DEFAULT_DEVICES_STORE,
    router_adapter: RouterAdapter | None = None,
) -> list[LanDevice]:
    """Descubre dispositivos en la LAN local y los cruza con alias guardados."""
    info = get_active_adapter_info()
    local_ip = str(info.get("local_ip") or "")
    local_mac = normalize_mac(str(info.get("mac_address") or ""))
    gateway_ip = str(info.get("gateway_ip") or "192.168.1.1")

    if active_sweep and local_ip:
        try:
            net = ipaddress.IPv4Network(f"{local_ip}/24", strict=False)
            targets = [str(host) for host in list(net.hosts())[:254] if str(host) != local_ip]
            with ThreadPoolExecutor(max_workers=48) as pool:
                list(pool.map(_ping_one, targets))
        except ValueError:
            pass

    known_map = load_device_aliases(store_path)
    seen_by_mac: dict[str, LanDevice] = {}

    if local_ip and local_mac:
        entry = known_map.get(local_mac, {})
        seen_by_mac[local_mac] = LanDevice(
            ip=local_ip,
            mac=local_mac,
            vendor=lookup_vendor(local_mac),
            hostname=socket.gethostname(),
            alias=str(entry.get("alias") or "Este PC"),
            is_new=False,
            is_this_pc=True,
        )

    for ip, mac in _read_arp_neighbors():
        if mac in seen_by_mac:
            continue
        entry = known_map.get(mac)
        is_gw = ip == gateway_ip
        alias = str(entry.get("alias") or "") if isinstance(entry, dict) else ""
        if is_gw and not alias:
            alias = "Router principal"
        seen_by_mac[mac] = LanDevice(
            ip=ip,
            mac=mac,
            vendor=lookup_vendor(mac),
            hostname=_resolve_hostname(ip),
            alias=alias,
            is_new=(entry is None and not is_gw),
            is_gateway=is_gw,
        )

    if router_adapter is not None and router_adapter.is_connected():
        for r_dev in router_adapter.list_devices():
            norm = normalize_mac(r_dev.mac)
            if norm not in seen_by_mac:
                seen_by_mac[norm] = r_dev

    # Persistimos automáticamente los dispositivos vistos (conservando el flag is_new solo en esta sesión)
    if seen_by_mac:
        store_path.parent.mkdir(parents=True, exist_ok=True)
        updated = dict(known_map)
        for mac, dev in seen_by_mac.items():
            if mac not in updated:
                updated[mac] = {"alias": dev.alias, "known": True}
        try:
            store_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    return sorted(
        seen_by_mac.values(),
        key=lambda d: (not d.is_gateway, not d.is_this_pc, ipaddress.IPv4Address(d.ip)),
    )
