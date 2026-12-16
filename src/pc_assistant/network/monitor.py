"""Diagnóstico de red local: tráfico, procesos activos, latencia 2 saltos, speedtest y Wi-Fi."""

from __future__ import annotations

import json
import re
import statistics
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field

import psutil
import requests

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(slots=True)
class PingStats:
    """Estadísticas de latencia, jitter y pérdida hacia un destino."""

    target: str
    avg_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float = 100.0
    reachable: bool = False


@dataclass(slots=True)
class NetProcessUsage:
    """Proceso local con conexiones de red activas."""

    pid: int
    name: str
    connections: int


@dataclass(slots=True)
class NetworkSnapshot:
    """Instantánea completa de la conexión de red actual."""

    adapter_name: str
    adapter_description: str
    link_speed: str
    local_ip: str
    gateway_ip: str
    dns_servers: list[str] = field(default_factory=list)
    download_mbps: float = 0.0
    upload_mbps: float = 0.0
    router_ping: PingStats = field(default_factory=lambda: PingStats(target="192.168.1.1"))
    internet_ping: PingStats = field(default_factory=lambda: PingStats(target="1.1.1.1"))
    bottleneck_diagnosis: str = ""
    top_network_processes: list[NetProcessUsage] = field(default_factory=list)


@dataclass(slots=True)
class SpeedTestResult:
    """Resultado de test de velocidad bajo demanda (Cloudflare)."""

    download_mbps: float
    upload_mbps: float
    latency_ms: float
    provider: str = "Cloudflare"


@dataclass(slots=True)
class WifiNetworkInfo:
    """Red Wi-Fi cercana detectada con su canal y señal."""

    ssid: str
    bssid: str
    signal_pct: int
    channel: int
    band: str


@dataclass(slots=True)
class WifiScanResult:
    """Resultado del escaneo de canales Wi-Fi cercanos."""

    available: bool
    message: str
    networks: list[WifiNetworkInfo] = field(default_factory=list)
    recommended_24ghz: int | None = None
    recommended_5ghz: int | None = None


def _run_powershell_json(script: str, timeout: int = 8) -> object | None:
    """Ejecuta un comando PowerShell que devuelve JSON estructurado (independiente del idioma)."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
        raw = proc.stdout.strip()
        if proc.returncode != 0 or not raw:
            return None
        return json.loads(raw)
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
        return None


def list_network_adapters() -> list[dict[str, str]]:
    """Lista los adaptadores de red activos (Status=Up) detectados en el PC."""
    script = (
        "$ads = Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' }; "
        "if (-not $ads) { '[]' } else { "
        "@($ads | Select-Object Name, InterfaceDescription, LinkSpeed, MacAddress) | ConvertTo-Json -Compress }"
    )
    data = _run_powershell_json(script, timeout=8)
    if isinstance(data, dict):
        data = [data]
    adapters: list[dict[str, str]] = []
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict) or not item.get("Name"):
                continue
            adapters.append(
                {
                    "name": str(item.get("Name") or ""),
                    "description": str(item.get("InterfaceDescription") or ""),
                    "link_speed": str(item.get("LinkSpeed") or "--"),
                    "mac_address": str(item.get("MacAddress") or ""),
                }
            )
    return adapters


def get_active_adapter_info(adapter_name: str | None = None) -> dict[str, object]:
    """Obtiene adaptador activo (o el seleccionado), IP, puerta de enlace (router) y DNS mediante PowerShell JSON."""
    if adapter_name:
        safe_name = adapter_name.replace("'", "''")
        cfg_select = (
            f"$cfg = Get-NetIPConfiguration -InterfaceAlias '{safe_name}' -ErrorAction SilentlyContinue | Select-Object -First 1; "
            "if (-not $cfg) { $cfg = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1 }; "
        )
    else:
        cfg_select = "$cfg = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1; "

    script = (
        cfg_select
        + "if (-not $cfg) { '{}' } else { "
        "$ad = Get-NetAdapter -Name $cfg.InterfaceAlias -ErrorAction SilentlyContinue; "
        "@{ "
        "  adapter_name = [string]$cfg.InterfaceAlias; "
        "  adapter_description = [string]($ad.InterfaceDescription); "
        "  link_speed = [string]($ad.LinkSpeed); "
        "  mac_address = [string]($ad.MacAddress); "
        "  local_ip = [string]($cfg.IPv4Address[0].IPAddress); "
        "  gateway_ip = [string]($cfg.IPv4DefaultGateway[0].NextHop); "
        "  dns_servers = @($cfg.DNSServer.ServerAddresses | Select-Object -First 4) "
        "} | ConvertTo-Json -Compress }"
    )
    data = _run_powershell_json(script, timeout=8)
    if isinstance(data, dict) and data.get("adapter_name"):
        return data
    return {
        "adapter_name": adapter_name or "Desconocido",
        "adapter_description": "",
        "link_speed": "--",
        "mac_address": "",
        "local_ip": "",
        "gateway_ip": "192.168.1.1",
        "dns_servers": [],
    }


def measure_throughput(sample_seconds: float = 0.5) -> tuple[float, float]:
    """Mide velocidad instantánea de bajada y subida del PC en Mbps."""
    c1 = psutil.net_io_counters()
    time.sleep(max(0.1, sample_seconds))
    c2 = psutil.net_io_counters()
    elapsed = max(0.1, sample_seconds)
    down_mbps = round(((c2.bytes_recv - c1.bytes_recv) * 8) / (elapsed * 1_000_000), 2)
    up_mbps = round(((c2.bytes_sent - c1.bytes_sent) * 8) / (elapsed * 1_000_000), 2)
    return max(0.0, down_mbps), max(0.0, up_mbps)


def measure_ping(target: str, count: int = 3) -> PingStats:
    """Mide latencia, jitter y pérdida usando Test-Connection JSON (sin regex de idioma)."""
    if not target:
        return PingStats(target=target)

    script = (
        f"$r = Test-Connection -ComputerName '{target}' -Count {max(1, count)} -ErrorAction SilentlyContinue; "
        "if (-not $r) { '[]' } else { @($r | Select-Object -ExpandProperty ResponseTime) | ConvertTo-Json -Compress }"
    )
    data = _run_powershell_json(script, timeout=max(6, count * 3))
    times: list[float] = []
    if isinstance(data, list):
        times = [float(x) for x in data if isinstance(x, (int, float))]
    elif isinstance(data, (int, float)):
        times = [float(data)]

    if not times:
        return PingStats(target=target, avg_ms=None, jitter_ms=None, packet_loss_pct=100.0, reachable=False)

    avg = round(statistics.mean(times), 1)
    jitter = round(statistics.stdev(times), 1) if len(times) > 1 else 0.0
    loss = round(((count - len(times)) / count) * 100.0, 1)
    return PingStats(
        target=target,
        avg_ms=avg,
        jitter_ms=jitter,
        packet_loss_pct=max(0.0, loss),
        reachable=True,
    )


def get_top_network_processes(top_n: int = 6) -> list[NetProcessUsage]:
    """Lista los procesos locales con más sockets de red activos."""
    counts: Counter[int] = Counter()
    try:
        for conn in psutil.net_connections(kind="inet"):
            if conn.pid and conn.pid > 0:
                counts[conn.pid] += 1
    except (psutil.AccessDenied, OSError):
        return []

    results: list[NetProcessUsage] = []
    for pid, total in counts.most_common(top_n):
        try:
            name = psutil.Process(pid).name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            name = f"PID {pid}"
        results.append(NetProcessUsage(pid=pid, name=name, connections=total))
    return results


def diagnose_bottleneck(router_ping: PingStats, internet_ping: PingStats) -> str:
    """Aísla si un problema de latencia está en la LAN local o en el proveedor (ISP)."""
    if not router_ping.reachable:
        return "Sin respuesta del router local: revisa el cable Ethernet o el estado del router."
    if not internet_ping.reachable:
        return "Router local OK, pero sin salida a Internet (posible caída del ISP o DNS)."
    if (router_ping.avg_ms or 0) > 15 or router_ping.packet_loss_pct > 0:
        return f"Latencia/pérdida detectada en tu LAN local hacia el router ({router_ping.avg_ms} ms)."
    if (internet_ping.avg_ms or 0) > 65 or internet_ping.packet_loss_pct > 0:
        return (
            f"Red local impecable ({router_ping.avg_ms} ms al router), "
            f"pero latencia elevada hacia Internet ({internet_ping.avg_ms} ms — posible congestión del ISP o descargas)."
        )
    return (
        f"Conexión estable: router {router_ping.avg_ms} ms · "
        f"Internet {internet_ping.avg_ms} ms (jitter {internet_ping.jitter_ms} ms)."
    )


def collect_network_snapshot(
    include_ping: bool = True,
    adapter_name: str | None = None,
) -> NetworkSnapshot:
    """Recoge una instantánea completa de la red local del PC."""
    info = get_active_adapter_info(adapter_name=adapter_name)
    gateway = str(info.get("gateway_ip") or "192.168.1.1")
    down_mbps, up_mbps = measure_throughput(sample_seconds=0.4)

    router_ping = measure_ping(gateway, count=3) if include_ping else PingStats(target=gateway)
    internet_ping = measure_ping("1.1.1.1", count=3) if include_ping else PingStats(target="1.1.1.1")
    diagnosis = diagnose_bottleneck(router_ping, internet_ping) if include_ping else "Diagnóstico de ping omitido."

    return NetworkSnapshot(
        adapter_name=str(info.get("adapter_name") or "Desconocido"),
        adapter_description=str(info.get("adapter_description") or ""),
        link_speed=str(info.get("link_speed") or "--"),
        local_ip=str(info.get("local_ip") or ""),
        gateway_ip=gateway,
        dns_servers=[str(d) for d in (info.get("dns_servers") or [])],
        download_mbps=down_mbps,
        upload_mbps=up_mbps,
        router_ping=router_ping,
        internet_ping=internet_ping,
        bottleneck_diagnosis=diagnosis,
        top_network_processes=get_top_network_processes(top_n=6),
    )


def run_speedtest(download_bytes: int = 10_000_000, upload_bytes: int = 3_000_000) -> SpeedTestResult:
    """Ejecuta un test de velocidad bajo demanda contra Cloudflare usando requests."""
    session = requests.Session()
    headers = {"User-Agent": "pc-assistant/0.3"}

    t0 = time.perf_counter()
    r_lat = session.get("https://speed.cloudflare.com/__down?bytes=1", headers=headers, timeout=8)
    r_lat.raise_for_status()
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    t1 = time.perf_counter()
    r_down = session.get(
        f"https://speed.cloudflare.com/__down?bytes={download_bytes}",
        headers=headers,
        timeout=20,
    )
    r_down.raise_for_status()
    down_sec = max(0.05, time.perf_counter() - t1)
    download_mbps = round((len(r_down.content) * 8) / (down_sec * 1_000_000), 1)

    payload = b"0" * upload_bytes
    t2 = time.perf_counter()
    r_up = session.post(
        "https://speed.cloudflare.com/__up",
        data=payload,
        headers=headers,
        timeout=20,
    )
    r_up.raise_for_status()
    up_sec = max(0.05, time.perf_counter() - t2)
    upload_mbps = round((upload_bytes * 8) / (up_sec * 1_000_000), 1)

    return SpeedTestResult(
        download_mbps=download_mbps,
        upload_mbps=upload_mbps,
        latency_ms=latency_ms,
        provider="Cloudflare",
    )


def parse_netsh_wlan_output(raw_output: str) -> WifiScanResult:
    """Parsea la salida de `netsh wlan show networks mode=bssid` en español o inglés."""
    lower = raw_output.lower()
    if any(
        phrase in lower
        for phrase in (
            "está apagada",
            "is powered down",
            "no wireless interface",
            "no hay ninguna interfaz",
            "location permission",
            "permiso de ubicación",
        )
    ):
        return WifiScanResult(
            available=False,
            message="Wi-Fi apagado o sin permiso de ubicación: actívalo temporalmente para escanear canales cercanos.",
        )

    networks: list[WifiNetworkInfo] = []
    current_ssid = ""
    current_bssid = ""
    current_signal = 0

    ssid_re = re.compile(r"^\s*SSID\s+\d+\s*:\s*(.*)$", re.IGNORECASE)
    bssid_re = re.compile(r"^\s*BSSID\s+\d+\s*:\s*([0-9a-f:]{17})", re.IGNORECASE)
    signal_re = re.compile(r"^\s*(?:Se.al|Signal)\s*:\s*(\d+)%", re.IGNORECASE)
    channel_re = re.compile(r"^\s*(?:Canal|Channel)\s*:\s*(\d+)", re.IGNORECASE)

    for line in raw_output.splitlines():
        if m := ssid_re.match(line):
            current_ssid = m.group(1).strip() or "(Oculta)"
        elif m := bssid_re.match(line):
            current_bssid = m.group(1).strip().lower()
            current_signal = 0
        elif m := signal_re.match(line):
            current_signal = int(m.group(1))
        elif m := channel_re.match(line):
            ch = int(m.group(1))
            band = "2.4 GHz" if ch <= 14 else "5 GHz"
            networks.append(
                WifiNetworkInfo(
                    ssid=current_ssid or "(Oculta)",
                    bssid=current_bssid,
                    signal_pct=current_signal,
                    channel=ch,
                    band=band,
                )
            )

    if not networks:
        return WifiScanResult(available=True, message="No se detectaron redes Wi-Fi cercanas.", networks=[])

    counts_24 = Counter(n.channel for n in networks if n.band == "2.4 GHz")
    counts_5 = Counter(n.channel for n in networks if n.band == "5 GHz")

    rec_24 = min((1, 6, 11), key=lambda ch: counts_24.get(ch, 0))
    rec_5 = min((36, 40, 44, 48, 149, 153, 157, 161), key=lambda ch: counts_5.get(ch, 0))

    return WifiScanResult(
        available=True,
        message=(
            f"Detectadas {len(networks)} señales cercanas. "
            f"Canales menos saturados sugeridos: 2.4 GHz -> canal {rec_24} | 5 GHz -> canal {rec_5}."
        ),
        networks=sorted(networks, key=lambda n: n.signal_pct, reverse=True),
        recommended_24ghz=rec_24,
        recommended_5ghz=rec_5,
    )


def scan_wifi_channels() -> WifiScanResult:
    """Escanea redes Wi-Fi cercanas para detectar congestión de canales."""
    try:
        proc = subprocess.run(
            ["netsh", "wlan", "show", "networks", "mode=bssid"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        return parse_netsh_wlan_output(combined)
    except (subprocess.SubprocessError, OSError) as exc:
        return WifiScanResult(available=False, message=f"No se pudo ejecutar el escaneo Wi-Fi: {exc}")
