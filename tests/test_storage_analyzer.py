"""Tests para el analizador de almacenamiento y su seguro anti-borrado."""

from __future__ import annotations

import os
from pathlib import Path
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
import pytest

from pc_assistant.i18n import get_language, set_language
from pc_assistant.policy import ActionBlockedError, PolicyEngine, RiskLevel
from pc_assistant.storage_analyzer import (
    StorageNode,
    execute_delete_storage_item,
    explain_storage_item,
    format_bytes,
    is_protected_storage_path,
    merge_smart_into_health,
    parse_disk_health_payload,
    plan_delete_storage_item,
    scan_directory_tree,
    storage_node_from_dict,
    storage_node_to_dict,
)
from pc_assistant.ui.integrity_tab import IntegrityTab
from pc_assistant.ui.storage_panel import _LAZY_MARKER, StorageAnalyzerWidget, _StorageScanWorker


def _app() -> QApplication:
    inst = QApplication.instance()
    return inst if isinstance(inst, QApplication) else QApplication([])


def test_protected_storage_paths_block_critical_and_allow_user_files() -> None:
    critical = (
        r"C:\\",
        r"C:\Windows",
        r"C:\Windows\System32\cmd.exe",
        r"C:\Program Files\Common Files",
        r"C:\Users",
        r"C:\Users\demo",
        r"C:\Users\demo\AppData\Local",
        r"C:\Users\demo\AppData\Roaming\Microsoft\Windows",
        r"C:\pagefile.sys",
        r"C:\Tools\ThrottleStop\ThrottleStop.exe",
    )
    for path in critical:
        protected, reason = is_protected_storage_path(path)
        assert protected is True, f"Debería proteger {path}"
        assert reason

    allowed = (
        r"C:\Users\demo\Downloads\juego_viejo.zip",
        r"D:\Juegos\SteamLibrary\steamapps",
    )
    for path in allowed:
        protected, _reason = is_protected_storage_path(path)
        assert protected is False, f"No debería bloquear {path}"


def test_scan_directory_tree_sorts_by_size_and_respects_cancel(tmp_path: Path) -> None:
    big_dir = tmp_path / "Videos"
    small_dir = tmp_path / "Notes"
    big_dir.mkdir()
    small_dir.mkdir()
    (big_dir / "clip.bin").write_bytes(b"a" * 4096)
    (small_dir / "todo.txt").write_bytes(b"b" * 128)
    (tmp_path / "root.dat").write_bytes(b"c" * 512)

    tree = scan_directory_tree(tmp_path)
    assert tree.size_bytes == 4096 + 128 + 512
    assert tree.children[0].name == "Videos"
    assert tree.children[0].size_bytes == 4096
    assert tree.children[1].name == "root.dat"
    assert tree.children[2].name == "Notes"
    assert format_bytes(1024 * 1024) == "1.00 MB"

    ev = threading.Event()
    ev.set()
    cancelled = scan_directory_tree(tmp_path, cancel_event=ev)
    assert cancelled.size_bytes == 0


def test_plan_and_execute_delete_blocks_protected_paths(tmp_path: Path) -> None:
    policy = PolicyEngine(auto_execute_safe=True)
    blocked_plan = plan_delete_storage_item(r"C:\Windows\System32", size_bytes=1024)
    assert blocked_plan.risk_level == RiskLevel.BLOCKED
    with pytest.raises(ActionBlockedError):
        execute_delete_storage_item(blocked_plan, policy, approved=True)

    user_file = tmp_path / "old_installer.exe"
    user_file.write_bytes(b"x" * 2048)
    ok_plan = plan_delete_storage_item(user_file, size_bytes=2048)
    assert ok_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION


def test_storage_panel_and_integrity_subtabs_render_all_languages(tmp_path: Path) -> None:
    _app()
    prev = get_language()
    try:
        for lang in ("es", "en", "ca"):
            set_language(lang)
            tab = IntegrityTab(policy=PolicyEngine(True))
            tab.apply_translations()
            assert tab.sub_tabs.count() == 2
            panel: StorageAnalyzerWidget = tab.storage_panel

            root_node = StorageNode(
                name="C:\\",
                path=r"C:\\",
                size_bytes=1000,
                is_dir=True,
                item_count=2,
                protected=True,
                protected_reason="Raíz",
                children=[
                    StorageNode("Windows", r"C:\Windows", 700, True, 1, True, "Sistema"),
                    StorageNode("TempUser", str(tmp_path / "TempUser"), 300, True, 1, False, ""),
                ],
            )
            panel.render_tree(root_node)
            assert panel.tree.topLevelItemCount() == 2

            # Seleccionar nodo protegido deshabilita botón eliminar y muestra explicación
            panel.tree.setCurrentItem(panel.tree.topLevelItem(0))
            assert panel.btn_delete.isEnabled() is False
            assert panel.btn_ask_ai.isEnabled() is True
            assert panel.lbl_explain.isHidden() is False
            assert hasattr(panel, "btn_scan_admin")

            # Seleccionar nodo de usuario habilita botón eliminar y emite ask_ai_requested
            panel.tree.setCurrentItem(panel.tree.topLevelItem(1))
            assert panel.btn_delete.isEnabled() is True
            emitted: list[str] = []
            tab.ask_ai_requested.connect(emitted.append)
            panel.btn_ask_ai.click()
            assert len(emitted) == 1 and "TempUser" in emitted[0]
            tab.shutdown_workers()
            tab.deleteLater()
    finally:
        set_language(prev)


def test_storage_node_json_roundtrip_and_explanations() -> None:
    root = StorageNode(
        name="C:\\",
        path=r"C:\\",
        size_bytes=1024,
        is_dir=True,
        item_count=1,
        protected=True,
        protected_reason="Raíz",
        children=[
            StorageNode("WinSxS", r"C:\Windows\WinSxS", 512, True, 5, True, "Sistema"),
        ],
    )
    rebuilt = storage_node_from_dict(storage_node_to_dict(root))
    assert rebuilt.name == "C:\\"
    assert len(rebuilt.children) == 1
    assert rebuilt.children[0].name == "WinSxS"

    prev = get_language()
    try:
        for lang in ("es", "en", "ca"):
            set_language(lang)
            for node in (
                StorageNode("WinSxS", r"C:\Windows\WinSxS", 10, True, 1, True, "Sistema"),
                StorageNode("hiberfil.sys", r"C:\hiberfil.sys", 10, False, 1, True, "Sistema"),
                StorageNode("DXCache", r"C:\Users\u\AppData\Local\DXCache", 10, True, 1, False, ""),
                StorageNode("Temp", r"C:\Users\u\AppData\Local\Temp", 10, True, 1, False, ""),
                StorageNode("MisProyectos", r"D:\MisProyectos", 10, True, 1, False, ""),
            ):
                txt = explain_storage_item(node)
                assert len(txt) > 15
    finally:
        set_language(prev)


def test_storage_scan_progress_handles_over_2gb_and_updates_banner() -> None:
    _app()
    panel = StorageAnalyzerWidget(policy=PolicyEngine(True))
    try:
        panel.loader.start("0")
        panel.loader.set_message("updated")
        assert panel.loader._label.text() == "updated"

        worker = _StorageScanWorker("C:\\", threading.Event())
        worker.progress.connect(lambda cnt, size_txt: panel.loader.set_message(f"{cnt} - {size_txt}"))
        worker.progress.emit(1234, format_bytes(5 * 1024**3))
        assert "5.00 GB" in panel.loader._label.text()
    finally:
        panel.shutdown_workers()
        panel.deleteLater()


def test_parse_disk_health_multi_drive_and_smart_merge() -> None:
    payload = {
        "partitions": [
            {"DriveLetter": "C", "DiskNumber": 0},
            {"DriveLetter": "F", "DiskNumber": 1},
            {"DriveLetter": "D", "DiskNumber": 2},
        ],
        "disks": [
            {
                "DeviceId": "0",
                "FriendlyName": "NVMe System",
                "MediaType": "SSD",
                "BusType": "NVMe",
                "HealthStatus": "Healthy",
                "OperationalStatus": "OK",
                "Size": 256_000_000_000,
            },
            {
                "DeviceId": "1",
                "FriendlyName": "SATA Games",
                "MediaType": "SSD",
                "BusType": "SATA",
                "HealthStatus": "Healthy",
                "OperationalStatus": "OK",
                "Size": 1_000_000_000_000,
            },
            {
                "DeviceId": "2",
                "FriendlyName": "Archive HDD",
                "MediaType": "HDD",
                "BusType": "SATA",
                "HealthStatus": "Warning",
                "OperationalStatus": "Predictive Failure",
                "Size": 2_000_000_000_000,
            },
        ],
    }
    health = parse_disk_health_payload(payload)
    assert set(health.keys()) == {"C", "F", "D"}
    assert health["C"].bus_type == "NVMe"
    assert health["D"].health_status == "Warning"

    merge_smart_into_health(
        health,
        {"0": {"temperature_c": 41, "wear_percent": 3, "power_on_hours": 1200, "read_errors": 0, "write_errors": 0}},
    )
    assert health["C"].temperature_c == 41
    assert health["C"].wear_percent == 3
    assert health["F"].temperature_c is None


def test_static_tree_breadcrumbs_lazy_placeholder_and_inplace_delete(tmp_path: Path) -> None:
    _app()
    panel = StorageAnalyzerWidget(policy=PolicyEngine(True))
    try:
        sub_file = StorageNode("clip.mp4", str(tmp_path / "Videos" / "clip.mp4"), 300, False, 1, False, "")
        videos_node = StorageNode("Videos", str(tmp_path / "Videos"), 300, True, 1, False, "", children=[sub_file])
        deep_node = StorageNode("DeepDir", str(tmp_path / "DeepDir"), 200, True, 4, False, "", children=[])
        root_node = StorageNode(
            name="C:\\",
            path=str(tmp_path),
            size_bytes=500,
            is_dir=True,
            item_count=5,
            protected=True,
            protected_reason="Raíz",
            children=[videos_node, deep_node],
        )
        panel.render_tree(root_node)

        videos_item = panel.tree.topLevelItem(0)
        deep_item = panel.tree.topLevelItem(1)
        assert deep_item.childCount() == 1
        assert deep_item.child(0).data(0, 0x0100) == _LAZY_MARKER  # Qt.ItemDataRole.UserRole

        clip_item = videos_item.child(0)
        panel.tree.setCurrentItem(clip_item)
        # Breadcrumbs: root > Videos > clip.mp4 (3 buttons)
        buttons = [
            panel._breadcrumb_layout.itemAt(i).widget()
            for i in range(panel._breadcrumb_layout.count())
            if panel._breadcrumb_layout.itemAt(i).widget() is not None
            and panel._breadcrumb_layout.itemAt(i).widget().objectName() == "chatMiniBtn"
        ]
        assert [b.text() for b in buttons] == [root_node.name, "Videos", "clip.mp4"]

        # Pulsar el breadcrumb padre selecciona Videos sin resetear el árbol
        buttons[1].click()
        assert panel.tree.currentItem() is videos_item
        assert panel.tree.topLevelItemCount() == 2

        # Borrado in-place descuenta 300 bytes a root_node sin re-escanear
        panel._remove_item_in_place(clip_item, sub_file)
        assert videos_item.childCount() == 0
        assert videos_node.size_bytes == 0
        assert root_node.size_bytes == 200
    finally:
        panel.shutdown_workers()
        panel.deleteLater()
