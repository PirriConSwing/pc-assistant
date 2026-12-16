"""Pruebas automatizadas de portabilidad real y ausencia de datos personales en el código."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pc_assistant.policy import PolicyEngine
from pc_assistant.ui.network_tab import NetworkTab

FORBIDDEN_PERSONAL_STRINGS = (
    "8C-04-BA-99-5E-74",
    "8C:04:BA:99:5E:74",
    "192.168.1.137",
    "i7-9750H",
    "6F/12L",
    "praws",
    "AQ.Ab8RN6",
    "CEREBRO-OBSIDIAN",
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_network_tab_adapts_dynamically_to_a_different_pc() -> None:
    """Simula el PC de un amigo (Wi-Fi 6E + Realtek GbE) y verifica detección dinámica."""
    _get_app()
    tab = NetworkTab(policy=PolicyEngine(auto_execute_safe=True))

    simulated_friend_adapters = [
        {
            "name": "Wi-Fi",
            "description": "Intel(R) Wi-Fi 6E AX211 160MHz",
            "link_speed": "1.2 Gbps",
            "mac_address": "AA-BB-CC-11-22-33",
        },
        {
            "name": "Ethernet 2",
            "description": "Realtek PCIe GbE Family Controller",
            "link_speed": "1 Gbps",
            "mac_address": "AA-BB-CC-44-55-66",
        },
    ]
    simulated_active = {"adapter_name": "Wi-Fi"}

    tab._apply_adapters_list(simulated_friend_adapters, simulated_active)

    assert tab.adapter_combo.count() == 2
    assert tab._adapter_name == "Wi-Fi"
    assert "Intel(R) Wi-Fi 6E AX211" in tab.adapter_combo.currentText()
    assert "2 adaptador(es)" in tab.lbl_adapters_count.text()
    tab.shutdown_workers()


def test_source_code_contains_no_personal_hardware_or_secrets() -> None:
    """Audita todo src/pc_assistant/ asegurando cero secretos o datos fijos de tu PC."""
    src_root = Path(__file__).resolve().parent.parent / "src" / "pc_assistant"
    py_files = list(src_root.rglob("*.py"))
    assert len(py_files) >= 10

    for py_file in py_files:
        text = py_file.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_PERSONAL_STRINGS:
            assert forbidden not in text, f"Dato personal '{forbidden}' encontrado en {py_file}"
