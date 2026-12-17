"""Panel de análisis de espacio en disco estático con breadcrumbs, salud física y seguro anti-borrado."""

from __future__ import annotations

import os
import subprocess
import threading

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.i18n import tr
from pc_assistant.policy import PolicyEngine, RiskLevel
from pc_assistant.storage_analyzer import (
    DiskHealthInfo,
    StorageNode,
    execute_delete_storage_item,
    explain_storage_item,
    format_bytes,
    list_drives,
    merge_smart_into_health,
    plan_delete_storage_item,
    read_disks_health,
    read_smart_reliability_elevated,
    run_elevated_storage_scan,
    scan_directory_tree,
)
from pc_assistant.ui.widgets import LoadingBanner

_LAZY_MARKER = "__LAZY__"


class _StorageScanWorker(QThread):
    """Escanea una ruta en segundo plano permitiendo cancelación inmediata."""

    progress = Signal(int, str)
    finished_tree = Signal(object, bool)
    failed = Signal(str)

    def __init__(self, target_path: str, cancel_event: threading.Event, elevated: bool = False) -> None:
        super().__init__()
        self._target_path = target_path
        self._cancel_event = cancel_event
        self._elevated = elevated

    def run(self) -> None:
        try:
            if self._elevated:
                node = run_elevated_storage_scan(
                    self._target_path,
                    cancel_event=self._cancel_event,
                )
                if node is None:
                    if self._cancel_event.is_set():
                        self.finished_tree.emit(None, True)
                    else:
                        self.failed.emit(tr("sto_admin_failed"))
                    return
                self.finished_tree.emit(node, self._cancel_event.is_set())
                return

            node = scan_directory_tree(
                self._target_path,
                max_depth=3,
                max_children_per_node=60,
                cancel_event=self._cancel_event,
                progress_cb=lambda count, b: self.progress.emit(count, format_bytes(b)),
            )
            self.finished_tree.emit(node, self._cancel_event.is_set())
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class _SubfolderLazyWorker(QThread):
    """Carga hijos bajo demanda de una carpeta profunda sin resetear el árbol."""

    finished_children = Signal(object, object)

    def __init__(self, parent_item: QTreeWidgetItem, target_path: str) -> None:
        super().__init__()
        self._parent_item = parent_item
        self._target_path = target_path

    def run(self) -> None:
        try:
            node = scan_directory_tree(
                self._target_path,
                max_depth=2,
                max_children_per_node=60,
            )
            self.finished_children.emit(self._parent_item, node)
        except Exception:
            self.finished_children.emit(self._parent_item, None)


class _DiskHealthWorker(QThread):
    """Lee la salud básica de todos los discos físicos sin UAC."""

    finished_health = Signal(object)

    def run(self) -> None:
        self.finished_health.emit(read_disks_health())


class _SmartReadWorker(QThread):
    """Lee contadores SMART/NVMe detallados con UAC puntual."""

    finished_smart = Signal(object)

    def run(self) -> None:
        self.finished_smart.emit(read_smart_reliability_elevated())


class StorageAnalyzerWidget(QWidget):
    """Árbol estático de almacenamiento por disco con breadcrumbs, salud física y seguro anti-borrado."""

    status_message = Signal(str)
    ask_ai_requested = Signal(str)

    def __init__(self, policy: PolicyEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.policy = policy
        self._cancel_event: threading.Event | None = None
        self._worker: _StorageScanWorker | None = None
        self._lazy_workers: list[_SubfolderLazyWorker] = []
        self._health_worker: _DiskHealthWorker | None = None
        self._smart_worker: _SmartReadWorker | None = None
        self._current_root: StorageNode | None = None
        self._disk_health_map: dict[str, DiskHealthInfo] = {}
        self._closing = False
        self._health_loaded = False
        self._build_ui()
        self.refresh_drives()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self.lbl_info = QLabel(tr("sto_info"))
        self.lbl_info.setWordWrap(True)
        root.addWidget(self.lbl_info)

        controls = QHBoxLayout()
        controls.setSpacing(8)

        self.lbl_drive = QLabel(tr("sto_drive_lbl"))
        self.drive_combo = QComboBox()
        self.drive_combo.setMinimumWidth(240)
        self.drive_combo.currentIndexChanged.connect(lambda _idx: self._update_disk_health_label())

        self.btn_scan = QPushButton(tr("sto_btn_scan"))
        self.btn_scan.setObjectName("primaryBtn")
        self.btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan.clicked.connect(lambda: self.start_scan())

        self.btn_scan_admin = QPushButton(tr("sto_btn_scan_admin"))
        self.btn_scan_admin.setObjectName("secondaryBtn")
        self.btn_scan_admin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan_admin.clicked.connect(self.start_admin_scan)

        self.btn_cancel = QPushButton(tr("sto_btn_cancel"))
        self.btn_cancel.setObjectName("secondaryBtn")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel_scan)

        controls.addWidget(self.lbl_drive)
        controls.addWidget(self.drive_combo, 1)
        controls.addWidget(self.btn_cancel)
        controls.addWidget(self.btn_scan_admin)
        controls.addWidget(self.btn_scan)
        root.addLayout(controls)

        health_row = QHBoxLayout()
        health_row.setSpacing(8)
        self.lbl_disk_health = QLabel(tr("sto_health_loading"))
        self.lbl_disk_health.setObjectName("presetMetaPill")
        self.lbl_disk_health.setWordWrap(True)

        self.btn_smart_admin = QPushButton(tr("sto_btn_smart_admin"))
        self.btn_smart_admin.setObjectName("secondaryBtn")
        self.btn_smart_admin.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_smart_admin.clicked.connect(self.read_smart_details_now)

        health_row.addWidget(self.lbl_disk_health, 1)
        health_row.addWidget(self.btn_smart_admin)
        root.addLayout(health_row)

        self.loader = LoadingBanner()
        root.addWidget(self.loader)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setVisible(False)
        root.addWidget(self.lbl_summary)

        self._breadcrumb_host = QWidget()
        self._breadcrumb_layout = QHBoxLayout(self._breadcrumb_host)
        self._breadcrumb_layout.setContentsMargins(0, 0, 0, 0)
        self._breadcrumb_layout.setSpacing(4)
        self._breadcrumb_host.setVisible(False)
        root.addWidget(self._breadcrumb_host)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setAlternatingRowColors(False)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemExpanded.connect(self._on_item_expanded)
        root.addWidget(self.tree, 1)

        self.lbl_explain = QLabel("")
        self.lbl_explain.setObjectName("presetMetaPill")
        self.lbl_explain.setWordWrap(True)
        self.lbl_explain.setVisible(False)
        root.addWidget(self.lbl_explain)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.lbl_selected = QLabel("")
        self.lbl_selected.setWordWrap(True)

        self.btn_open_explorer = QPushButton(tr("sto_btn_open_explorer"))
        self.btn_open_explorer.setObjectName("secondaryBtn")
        self.btn_open_explorer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_explorer.setEnabled(False)
        self.btn_open_explorer.clicked.connect(self.open_selected_in_explorer)

        self.btn_ask_ai = QPushButton(tr("sto_btn_ask_ai"))
        self.btn_ask_ai.setObjectName("secondaryBtn")
        self.btn_ask_ai.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ask_ai.setEnabled(False)
        self.btn_ask_ai.clicked.connect(self.ask_ai_about_selected)

        self.btn_delete = QPushButton(tr("sto_btn_delete"))
        self.btn_delete.setObjectName("disableBtn")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self.delete_selected_item)

        footer.addWidget(self.lbl_selected, 1)
        footer.addWidget(self.btn_open_explorer)
        footer.addWidget(self.btn_ask_ai)
        footer.addWidget(self.btn_delete)
        root.addLayout(footer)

        self._update_headers()

    def _update_headers(self) -> None:
        self.tree.setHeaderLabels(
            [
                tr("sto_col_name"),
                tr("sto_col_size"),
                tr("sto_col_pct"),
                tr("sto_col_items"),
                tr("sto_col_status"),
            ]
        )

    def refresh_drives(self) -> None:
        """Recarga la lista de unidades físicas/lógicas disponibles."""
        prev_data = self.drive_combo.currentData()
        self.drive_combo.clear()
        for drv in list_drives():
            text = (
                f"{drv.mountpoint} · {format_bytes(drv.used_bytes)} / "
                f"{format_bytes(drv.total_bytes)} ({drv.percent:.0f}%)"
            )
            self.drive_combo.addItem(text, userData=drv.mountpoint)
        if prev_data:
            idx = self.drive_combo.findData(prev_data)
            if idx >= 0:
                self.drive_combo.setCurrentIndex(idx)
        self._update_disk_health_label()

    def refresh_disk_health(self) -> None:
        """Consulta en segundo plano (sin UAC) el tipo y salud física de cada disco."""
        if self._closing:
            return
        if self._health_worker is not None and self._health_worker.isRunning():
            return
        worker = _DiskHealthWorker()
        worker.finished_health.connect(self._on_disk_health_loaded)
        self._health_worker = worker
        worker.start()

    def _on_disk_health_loaded(self, health_map: dict[str, DiskHealthInfo]) -> None:
        self._disk_health_map = health_map or {}
        self._update_disk_health_label()

    def _selected_drive_letter(self) -> str:
        mp = str(self.drive_combo.currentData() or "").strip()
        return mp.rstrip(":\\/").upper()

    def _update_disk_health_label(self) -> None:
        letter = self._selected_drive_letter()
        info = self._disk_health_map.get(letter)
        if info is None:
            self.lbl_disk_health.setText(tr("sto_health_na"))
            return

        kind = f"{info.media_type} {info.bus_type}".strip() or info.bus_type or info.media_type
        low_health = info.health_status.lower()
        if low_health == "healthy":
            health_txt = f"● {tr('sto_health_ok')}"
        elif low_health == "warning":
            health_txt = f"⚠ {tr('sto_health_warn')}"
        else:
            health_txt = f"✖ {tr('sto_health_bad')} ({info.health_status})"

        parts = [f"💾 {info.friendly_name}", kind, health_txt]
        if info.wear_percent is not None:
            life = max(0, min(100, 100 - info.wear_percent))
            parts.append(tr("sto_smart_life_fmt").format(life=life))
        if info.temperature_c is not None and info.temperature_c > 0:
            parts.append(tr("sto_smart_temp_fmt").format(temp=info.temperature_c))
        if info.power_on_hours is not None:
            parts.append(tr("sto_smart_hours_fmt").format(hours=info.power_on_hours))
        if info.read_errors is not None or info.write_errors is not None:
            total_err = (info.read_errors or 0) + (info.write_errors or 0)
            parts.append(tr("sto_smart_errors_fmt").format(errs=total_err))

        self.lbl_disk_health.setText(" · ".join(p for p in parts if p))

    def read_smart_details_now(self) -> None:
        """Pide UAC puntual para leer desgaste SSD, temperatura, horas y errores SMART."""
        if self._smart_worker is not None and self._smart_worker.isRunning():
            return
        ans = QMessageBox.question(
            self,
            tr("sto_smart_confirm_title"),
            tr("sto_smart_confirm_body"),
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.btn_smart_admin.setEnabled(False)
        worker = _SmartReadWorker()
        worker.finished_smart.connect(self._on_smart_loaded)
        self._smart_worker = worker
        worker.start()

    def _on_smart_loaded(self, smart_map: dict[str, dict[str, int | None]]) -> None:
        self.btn_smart_admin.setEnabled(True)
        if not smart_map:
            self.status_message.emit(tr("sto_smart_failed"))
            return
        merge_smart_into_health(self._disk_health_map, smart_map)
        self._update_disk_health_label()

    def start_admin_scan(self) -> None:
        """Solicita confirmación a priori y lanza un escaneo completo con elevación UAC puntual."""
        if self._worker is not None and self._worker.isRunning():
            return
        ans = QMessageBox.question(
            self,
            tr("sto_admin_confirm_title"),
            tr("sto_admin_confirm_body"),
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.start_scan(elevated=True)

    def start_scan(self, path: str | None = None, elevated: bool = False) -> None:
        """Lanza el escaneo de disco en segundo plano."""
        if self._worker is not None and self._worker.isRunning():
            return
        target = path or str(self.drive_combo.currentData() or "")
        if not target:
            return
        self._cancel_event = threading.Event()
        self.btn_scan.setEnabled(False)
        self.btn_scan_admin.setEnabled(False)
        self.btn_cancel.setVisible(True)
        self.btn_cancel.setEnabled(True)
        banner_msg = (
            tr("sto_admin_scanning")
            if elevated
            else tr("sto_scanning_fmt").format(path=target, items=0, size="0 B")
        )
        self.loader.start(banner_msg)

        worker = _StorageScanWorker(target, self._cancel_event, elevated=elevated)
        worker.progress.connect(
            lambda cnt, size_txt, p=target: self.loader.set_message(
                tr("sto_scanning_fmt").format(path=p, items=cnt, size=size_txt)
            )
        )
        worker.finished_tree.connect(self._on_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        self._worker = worker
        worker.start()

    def cancel_scan(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.btn_cancel.setEnabled(False)

    def _on_scan_failed(self, err: str) -> None:
        self.loader.stop()
        self.btn_scan.setEnabled(True)
        self.btn_scan_admin.setEnabled(True)
        self.btn_cancel.setVisible(False)
        self.status_message.emit(err)

    def _on_scan_finished(self, root_node: StorageNode | None, cancelled: bool) -> None:
        self.loader.stop()
        self.btn_scan.setEnabled(True)
        self.btn_scan_admin.setEnabled(True)
        self.btn_cancel.setVisible(False)
        if cancelled or root_node is None:
            self.status_message.emit(tr("sto_cancelled"))
            return
        self.render_tree(root_node)

    def render_tree(self, root_node: StorageNode) -> None:
        """Puebla el árbol estático con los nodos ordenados de mayor a menor tamaño."""
        self._current_root = root_node
        self.tree.clear()
        parent_total = max(1, root_node.size_bytes)
        for child in root_node.children:
            self.tree.addTopLevelItem(self._build_tree_item(child, parent_total))

        summary = tr("sto_done_fmt").format(
            path=root_node.path,
            size=format_bytes(root_node.size_bytes),
            items=root_node.item_count,
        )
        self.lbl_summary.setText(summary)
        self.lbl_summary.setVisible(True)
        self.status_message.emit(summary)
        self._update_breadcrumbs(None)
        self._on_selection_changed()

    def _build_tree_item(self, node: StorageNode, parent_bytes: int) -> QTreeWidgetItem:
        pct = min(100.0, (node.size_bytes / max(1, parent_bytes)) * 100.0)
        icon_prefix = "📁 " if node.is_dir else "📄 "
        status_txt = tr("sto_status_protected") if node.protected else tr("sto_status_safe")
        items_txt = f"{node.item_count:,}" if node.is_dir else "1"
        item = QTreeWidgetItem(
            [
                f"{icon_prefix}{node.name}",
                format_bytes(node.size_bytes),
                f"{pct:.1f}%",
                items_txt,
                status_txt,
            ]
        )
        item.setData(0, Qt.ItemDataRole.UserRole, node)
        if node.protected:
            item.setToolTip(4, node.protected_reason)
            item.setToolTip(0, node.protected_reason)

        child_base = max(1, node.size_bytes)
        if node.children:
            for child in node.children:
                item.addChild(self._build_tree_item(child, child_base))
        elif node.is_dir and node.item_count > 0:
            placeholder = QTreeWidgetItem([tr("sto_loading_sub"), "", "", "", ""])
            placeholder.setData(0, Qt.ItemDataRole.UserRole, _LAZY_MARKER)
            item.addChild(placeholder)
        return item

    def _on_item_expanded(self, item: QTreeWidgetItem) -> None:
        """Si una carpeta profunda tiene marcador perezoso, carga sus hijos in-place."""
        if item.childCount() != 1:
            return
        first_child = item.child(0)
        if first_child.data(0, Qt.ItemDataRole.UserRole) != _LAZY_MARKER:
            return
        node = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(node, StorageNode) or not node.is_dir:
            return
        worker = _SubfolderLazyWorker(item, node.path)
        worker.finished_children.connect(self._on_lazy_children_loaded)
        self._lazy_workers.append(worker)
        worker.finished.connect(
            lambda w=worker: self._lazy_workers.remove(w) if w in self._lazy_workers else None
        )
        worker.start()

    def _on_lazy_children_loaded(self, parent_item: QTreeWidgetItem, scanned: StorageNode | None) -> None:
        try:
            if parent_item.childCount() == 1 and parent_item.child(0).data(0, Qt.ItemDataRole.UserRole) == _LAZY_MARKER:
                parent_item.takeChild(0)
            if scanned is None:
                return
            parent_node = parent_item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(parent_node, StorageNode):
                parent_node.children = list(scanned.children)
            base = max(1, scanned.size_bytes)
            for child in scanned.children:
                parent_item.addChild(self._build_tree_item(child, base))
        except RuntimeError:
            pass

    def _selected_item_and_node(self) -> tuple[QTreeWidgetItem | None, StorageNode | None]:
        items = self.tree.selectedItems()
        if not items:
            return None, None
        item = items[0]
        node = item.data(0, Qt.ItemDataRole.UserRole)
        return (item, node) if isinstance(node, StorageNode) else (item, None)

    def _selected_node(self) -> StorageNode | None:
        _item, node = self._selected_item_and_node()
        return node

    def _clear_breadcrumbs(self) -> None:
        while self._breadcrumb_layout.count():
            child = self._breadcrumb_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

    def _focus_tree_item(self, item: QTreeWidgetItem | None) -> None:
        """Salta a una carpeta padre desde el breadcrumb sin volver a escanear."""
        if item is None:
            self.tree.clearSelection()
            self.tree.scrollToTop()
            return
        self.tree.setCurrentItem(item)
        item.setExpanded(True)
        self.tree.scrollToItem(item)

    def _update_breadcrumbs(self, selected_item: QTreeWidgetItem | None) -> None:
        """Construye la ruta de breadcrumbs clicable encima del árbol estático."""
        self._clear_breadcrumbs()
        if self._current_root is None:
            self._breadcrumb_host.setVisible(False)
            return

        root_btn = QPushButton(self._current_root.name)
        root_btn.setObjectName("chatMiniBtn")
        root_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        root_btn.clicked.connect(lambda: self._focus_tree_item(None))
        self._breadcrumb_layout.addWidget(root_btn)

        chain: list[tuple[str, QTreeWidgetItem]] = []
        cur = selected_item
        while cur is not None:
            node = cur.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(node, StorageNode):
                chain.append((node.name, cur))
            cur = cur.parent()

        for name, item_ref in reversed(chain):
            sep = QLabel("›")
            self._breadcrumb_layout.addWidget(sep)
            btn = QPushButton(name)
            btn.setObjectName("chatMiniBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, target=item_ref: self._focus_tree_item(target))
            self._breadcrumb_layout.addWidget(btn)

        self._breadcrumb_layout.addStretch(1)
        self._breadcrumb_host.setVisible(True)

    def _on_selection_changed(self) -> None:
        item, node = self._selected_item_and_node()
        self._update_breadcrumbs(item if node is not None else None)
        if node is None:
            self.lbl_selected.setText("")
            self.lbl_explain.setText("")
            self.lbl_explain.setVisible(False)
            self.btn_open_explorer.setEnabled(False)
            self.btn_ask_ai.setEnabled(False)
            self.btn_delete.setEnabled(False)
            self.btn_delete.setToolTip("")
            return
        self.lbl_selected.setText(node.path)
        self.lbl_explain.setText(f"💡 {explain_storage_item(node)}")
        self.lbl_explain.setVisible(True)
        self.btn_open_explorer.setEnabled(True)
        self.btn_ask_ai.setEnabled(True)
        if node.protected:
            self.btn_delete.setEnabled(False)
            self.btn_delete.setToolTip(node.protected_reason or tr("sto_status_protected"))
        else:
            self.btn_delete.setEnabled(True)
            self.btn_delete.setToolTip(tr("sto_btn_delete"))

    def ask_ai_about_selected(self) -> None:
        """Envía al Chat IA una consulta contextual sobre el elemento seleccionado."""
        node = self._selected_node()
        if node is None:
            return
        status_txt = tr("sto_status_protected") if node.protected else tr("sto_status_safe")
        prompt = tr("sto_ai_prompt_fmt").format(
            name=node.name,
            path=node.path,
            size=format_bytes(node.size_bytes),
            status=status_txt,
        )
        self.ask_ai_requested.emit(prompt)

    def open_selected_in_explorer(self) -> None:
        node = self._selected_node()
        if node is None or not os.path.exists(node.path):
            return
        try:
            subprocess.Popen(["explorer", f"/select,{node.path}"])
        except Exception:
            pass

    def _remove_item_in_place(self, item: QTreeWidgetItem, deleted_node: StorageNode) -> None:
        """Elimina la fila borrada y descuenta su tamaño a los ancestros sin re-escanear."""
        removed_bytes = max(0, deleted_node.size_bytes)
        removed_items = max(1, deleted_node.item_count)

        parent = item.parent()
        if parent is not None:
            parent.removeChild(item)
        else:
            idx = self.tree.indexOfTopLevelItem(item)
            if idx >= 0:
                self.tree.takeTopLevelItem(idx)

        cur = parent
        while cur is not None:
            pnode = cur.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(pnode, StorageNode):
                pnode.size_bytes = max(0, pnode.size_bytes - removed_bytes)
                pnode.item_count = max(0, pnode.item_count - removed_items)
                cur.setText(1, format_bytes(pnode.size_bytes))
                cur.setText(3, f"{pnode.item_count:,}" if pnode.is_dir else "1")
            cur = cur.parent()

        if self._current_root is not None:
            self._current_root.size_bytes = max(0, self._current_root.size_bytes - removed_bytes)
            self._current_root.item_count = max(0, self._current_root.item_count - removed_items)
            self.lbl_summary.setText(
                tr("sto_done_fmt").format(
                    path=self._current_root.path,
                    size=format_bytes(self._current_root.size_bytes),
                    items=self._current_root.item_count,
                )
            )
        self._on_selection_changed()

    def delete_selected_item(self) -> None:
        item, node = self._selected_item_and_node()
        if item is None or node is None:
            return
        plan = plan_delete_storage_item(node.path, size_bytes=node.size_bytes)
        if plan.risk_level == RiskLevel.BLOCKED:
            QMessageBox.warning(self, tr("sto_delete_blocked_title"), plan.summary)
            return

        ans = QMessageBox.question(
            self,
            tr("sto_delete_confirm_title"),
            tr("sto_delete_confirm_body").format(
                name=node.name,
                size=format_bytes(node.size_bytes),
                path=node.path,
            ),
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        ok = execute_delete_storage_item(plan, self.policy, approved=True)
        if ok:
            self.status_message.emit(tr("sto_delete_ok").format(name=node.name))
            self._remove_item_in_place(item, node)
        else:
            QMessageBox.warning(
                self,
                tr("sto_delete_confirm_title"),
                tr("sto_delete_err").format(name=node.name),
            )

    def apply_translations(self) -> None:
        """Actualiza los textos del panel al idioma activo."""
        self.lbl_info.setText(tr("sto_info"))
        self.lbl_drive.setText(tr("sto_drive_lbl"))
        self.btn_scan.setText(tr("sto_btn_scan"))
        self.btn_scan_admin.setText(tr("sto_btn_scan_admin"))
        self.btn_cancel.setText(tr("sto_btn_cancel"))
        self.btn_smart_admin.setText(tr("sto_btn_smart_admin"))
        self.btn_open_explorer.setText(tr("sto_btn_open_explorer"))
        self.btn_ask_ai.setText(tr("sto_btn_ask_ai"))
        self.btn_delete.setText(tr("sto_btn_delete"))
        self._update_headers()
        self._update_disk_health_label()
        if self._current_root is not None:
            self.render_tree(self._current_root)
        else:
            self._on_selection_changed()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if not self._health_loaded and not self._closing:
            self._health_loaded = True
            self.refresh_disk_health()

    def shutdown_workers(self) -> None:
        """Espera a que terminen los hilos activos de escaneo/salud antes de cerrar."""
        self._closing = True
        if self._cancel_event is not None:
            self._cancel_event.set()
        for worker in (self._worker, self._health_worker, self._smart_worker, *self._lazy_workers):
            if worker is not None and worker.isRunning():
                worker.wait(1500)
