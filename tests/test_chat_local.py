"""Pruebas unitarias para el enrutador local del chat rápido."""

from pathlib import Path

from pc_assistant.chat_local import execute_confirmed_plan, handle_local_message
from pc_assistant.config import Settings
from pc_assistant.network.monitor import NetProcessUsage, NetworkSnapshot
from pc_assistant.policy import PolicyEngine, RiskLevel


def test_chat_help_and_status() -> None:
    settings = Settings()
    policy = PolicyEngine(auto_execute_safe=True)

    help_res = handle_local_message("ayuda", settings=settings, policy=policy)
    assert "estado" in help_res.text
    assert help_res.pending_plan is None

    status_res = handle_local_message("estado", settings=settings, policy=policy)
    assert "CPU:" in status_res.text
    assert "RAM:" in status_res.text


def test_chat_organize_returns_pending_plan_and_executes_when_confirmed(tmp_path: Path) -> None:
    sample = tmp_path / "nota.txt"
    sample.write_text("hola", encoding="utf-8")

    settings = Settings()
    policy = PolicyEngine(auto_execute_safe=True)

    reply = handle_local_message(f'organizar "{tmp_path}"', settings=settings, policy=policy)
    assert reply.pending_plan is not None
    assert reply.pending_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION
    assert sample.exists()  # No se movió antes de confirmar

    outcome = execute_confirmed_plan(reply.pending_plan, policy=policy)
    assert "1 archivo(s) movido(s)" in outcome
    assert (tmp_path / "Documents" / "nota.txt").exists()


def test_chat_local_supports_optimization_and_network_diagnostics(monkeypatch) -> None:
    settings = Settings()
    policy = PolicyEngine(auto_execute_safe=True)

    opt_res = handle_local_message(
        "Analiza las aplicaciones activas que más consumen en mi PC y sugiéreme cómo optimizarlas.",
        settings=settings,
        policy=policy,
    )
    assert "Recomendaciones de optimización" in opt_res.text

    fake_net = NetworkSnapshot(
        adapter_name="Ethernet",
        adapter_description="Intel Ethernet",
        link_speed="1 Gbps",
        local_ip="192.168.1.50",
        gateway_ip="192.168.1.1",
        dns_servers=["1.1.1.1"],
        download_mbps=12.4,
        upload_mbps=3.1,
        router_ping=None,
        internet_ping=None,
        top_network_processes=[NetProcessUsage(1234, "chrome.exe", 8)],
        bottleneck_diagnosis="Red estable",
    )
    monkeypatch.setattr("pc_assistant.chat_local.collect_network_snapshot", lambda include_ping=True: fake_net)

    net_res = handle_local_message("Haz un diagnóstico rápido de mi red", settings=settings, policy=policy)
    assert "Ethernet" in net_res.text
    assert "Red estable" in net_res.text
    assert "chrome.exe" in net_res.text
