"""Pruebas unitarias para el módulo de monitoreo del sistema."""

from pc_assistant.config import Settings
from pc_assistant.monitor import collect_snapshot, format_snapshot_text, parse_nvidia_smi_output


def test_collect_snapshot_returns_valid_metrics() -> None:
    settings = Settings(cpu_alert_threshold=99.9, ram_alert_threshold=99.9, disk_alert_threshold=99.9)
    snap = collect_snapshot(settings=settings, top_n=3, cpu_interval=0.05)

    assert 0.0 <= snap.cpu_percent <= 100.0
    assert snap.cpu_cores_logical >= 1
    assert snap.ram_total_gb > 0
    assert 0.0 <= snap.ram_percent <= 100.0
    assert len(snap.disks) >= 1
    assert len(snap.top_memory_processes) <= 3


def test_format_snapshot_text_contains_sections() -> None:
    snap = collect_snapshot(top_n=2, cpu_interval=0.05)
    text = format_snapshot_text(snap)

    assert "CPU:" in text
    assert "RAM:" in text
    assert "Discos:" in text
    assert "Alertas:" in text


def test_parse_nvidia_smi_output_extracts_gpu_metrics() -> None:
    gpu = parse_nvidia_smi_output("NVIDIA GeForce RTX 2060, 42, 2048, 6144, 65.0\n")
    assert gpu is not None
    assert gpu.available is True
    assert gpu.name == "NVIDIA GeForce RTX 2060"
    assert gpu.util_percent == 42.0
    assert gpu.vram_used_mb == 2048.0
    assert gpu.vram_total_mb == 6144.0
    assert gpu.temp_c == 65.0
    assert parse_nvidia_smi_output("") is None
