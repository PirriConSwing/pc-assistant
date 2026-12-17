"""Panel de análisis de espacio en disco con seguro anti-borrado."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import threading

from PySide6.QtCore import Qt, QThread, Signal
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
    StorageNode,
    execute_delete_storage_item,
    explain_storage_item,
    format_bytes,
    list_drives,
    plan_delete_storage_item,
    run_elevated_storage_scan,
    scan_directory_tree,
)
from pc_assistant.ui.widgets import LoadingBanner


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


class StorageAnalyzerWidget(QWidget):
    """Árbol interactivo de uso de almacenamiento por disco con protección de sistema."""

    status_message = Signal(str)
    ask_ai_requested = Signal(str)

    def __init__(self, policy: PolicyEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.policy = policy
        self._cancel_event: threading.Event | None = None
        self._worker: _StorageScanWorker | None = None
        self._current_root: StorageNode | None = None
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

        self.btn_up = QPushButton(tr("sto_btn_up"))
        self.btn_up.setObjectName("secondaryBtn")
        self.btn_up.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_up.setEnabled(False)
        self.btn_up.clicked.connect(self.navigate_up)

        controls.addWidget(self.lbl_drive)
        controls.addWidget(self.drive_combo, 1)
        controls.addWidget(self.btn_up)
        controls.addWidget(self.btn_cancel)
        controls.addWidget(self.btn_scan_admin)
        controls.addWidget(self.btn_scan)
        root.addLayout(controls)

        self.loader = LoadingBanner()
        root.addWidget(self.loader)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setVisible(False)
        root.addWidget(self.lbl_summary)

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
        self.tree.itemDoubleClicked.connect(self._on_item_double_clicked)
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
        """Lanza el escaneo de disco o subcarpeta en segundo plano."""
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
        """Puebla el árbol con los nodos ordenados de mayor a menor tamaño."""
        self._current_root = root_node
        self.tree.clear()
        parent_total = max(1, root_node.size_bytes)
        for child in root_node.children:
            self.tree.addTopLevelItem(self._build_tree_item(child, parent_total))

        p = Path(root_node.path)
        self.btn_up.setEnabled(p.parent != p)
        summary = tr("sto_done_fmt").format(
            path=root_node.path,
            size=format_bytes(root_node.size_bytes),
            items=root_node.item_count,
        )
        self.lbl_summary.setText(summary)
        self.lbl_summary.setVisible(True)
        self.status_message.emit(summary)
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
        for child in node.children:
            item.addChild(self._build_tree_item(child, child_base))
        return item

    def _selected_node(self) -> StorageNode | None:
        items = self.tree.selectedItems()
        if not items:
            return None
        node = items[0].data(0, Qt.ItemDataRole.UserRole)
        return node if isinstance(node, StorageNode) else None

    def _on_selection_changed(self) -> None:
        node = self._selected_node()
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

    def _on_item_double_clicked(self, item: QTreeWidgetItem) -> None:
        node = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(node, StorageNode) and node.is_dir:
            self.start_scan(node.path)

    def navigate_up(self) -> None:
        if self._current_root is None:
            return
        parent = Path(self._current_root.path).parent
        if str(parent) != self._current_root.path:
            self.start_scan(str(parent))

    def open_selected_in_explorer(self) -> None:
        node = self._selected_node()
        if node is None or not os.path.exists(node.path):
            return
        try:
            subprocess.Popen(["explorer", f"/select,{node.path}"])
        except Exception:
            pass

    def delete_selected_item(self) -> None:
        node = self._selected_node()
        if node is None:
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
            if self._current_root is not None:
                self.start_scan(self._current_root.path)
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
        self.btn_up.setText(tr("sto_btn_up"))
        self.btn_open_explorer.setText(tr("sto_btn_open_explorer"))
        self.btn_ask_ai.setText(tr("sto_btn_ask_ai"))
        self.btn_delete.setText(tr("sto_btn_delete"))
        self._update_headers()
        if self._current_root is not None:
            self.render_tree(self._current_root)
        else:
            self._on_selection_changed()
