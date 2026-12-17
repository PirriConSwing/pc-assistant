"""Diálogo de actualización en 1 clic desde GitHub Releases (Portable y código/dev)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import webbrowser

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pc_assistant.i18n import tr
from pc_assistant.updater import (
    UpdateInfo,
    download_update_zip,
    launch_dev_restarter,
    launch_portable_updater,
    run_git_pull_update,
)


class _DownloadUpdateWorker(QThread):
    """Descarga el ZIP portable en segundo plano reportando progreso."""

    progress = Signal(int)
    finished_zip = Signal(str)
    failed = Signal(str)

    def __init__(self, download_url: str, dest_path: Path) -> None:
        super().__init__()
        self._url = download_url
        self._dest = dest_path

    def run(self) -> None:
        try:
            out = download_update_zip(self._url, self._dest, progress_cb=self.progress.emit)
            self.finished_zip.emit(str(out))
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class UpdateDialog(QDialog):
    """Muestra novedades de la nueva versión y aplica actualización preservando .env y data/."""

    def __init__(
        self,
        info: UpdateInfo,
        on_restart_requested=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._info = info
        self._on_restart_requested = on_restart_requested
        self._worker: _DownloadUpdateWorker | None = None
        self.setWindowTitle(tr("upd_available_title").format(ver=info.latest_version))
        self.resize(520, 380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel(tr("upd_version_line").format(cur=info.current_version, new=info.latest_version))
        header.setStyleSheet("font-size: 14px; font-weight: 800; color: #ffd8b3;")
        layout.addWidget(header)

        safe_note = QLabel(tr("upd_safe_note"))
        safe_note.setWordWrap(True)
        safe_note.setStyleSheet("color: #a7f3d0; font-size: 12px;")
        layout.addWidget(safe_note)

        self.notes_view = QPlainTextEdit()
        self.notes_view.setReadOnly(True)
        self.notes_view.setPlainText(info.notes or tr("upd_notes_fallback"))
        layout.addWidget(self.notes_view, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #c7b8e8; font-size: 12px;")
        layout.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        self.btn_open_github = QPushButton(tr("upd_btn_open"))
        self.btn_open_github.setObjectName("secondaryBtn")
        self.btn_open_github.clicked.connect(lambda: webbrowser.open(info.release_url))
        btns.addWidget(self.btn_open_github)
        btns.addStretch(1)

        is_portable = bool(getattr(sys, "frozen", False)) and bool(info.download_url)
        if is_portable:
            self.btn_primary = QPushButton(tr("upd_btn_install"))
            self.btn_primary.setObjectName("primaryBtn")
            self.btn_primary.clicked.connect(self._start_portable_update)
        else:
            self.btn_primary = QPushButton(tr("upd_btn_git_pull"))
            self.btn_primary.setObjectName("primaryBtn")
            self.btn_primary.clicked.connect(self._run_git_update)
        btns.addWidget(self.btn_primary)

        btn_close = QPushButton(tr("btn_close"))
        btn_close.setObjectName("secondaryBtn")
        btn_close.clicked.connect(self.reject)
        btns.addWidget(btn_close)
        layout.addLayout(btns)

    def _start_portable_update(self) -> None:
        self.btn_primary.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.lbl_status.setText(tr("upd_downloading"))

        dest = Path(tempfile.gettempdir()) / (self._info.asset_name or f"PC-Assistant-v{self._info.latest_version}.zip")
        self._worker = _DownloadUpdateWorker(self._info.download_url, dest)
        self._worker.progress.connect(self.progress_bar.setValue)
        self._worker.finished_zip.connect(self._on_zip_ready)
        self._worker.failed.connect(self._on_download_error)
        self._worker.start()

    def _on_zip_ready(self, zip_str: str) -> None:
        self.lbl_status.setText(tr("upd_applying"))
        launch_portable_updater(Path(zip_str))
        self.accept()
        if self._on_restart_requested is not None:
            self._on_restart_requested()

    def _on_download_error(self, err: str) -> None:
        self.btn_primary.setEnabled(True)
        self.progress_bar.setVisible(False)
        err_msg = tr("msg_upd_dl_err").format(err=err)
        self.lbl_status.setText(err_msg)
        QMessageBox.warning(self, tr("msg_upd_title"), err_msg)

    def _run_git_update(self) -> None:
        self.btn_primary.setEnabled(False)
        ok, msg = run_git_pull_update()
        already_latest = msg.strip().lower() in {"already up to date.", "already up-to-date."}
        if already_latest:
            msg = tr("msg_upd_git_uptodate")
        self.btn_primary.setEnabled(True)
        self.lbl_status.setText(msg)
        if ok and already_latest:
            QMessageBox.information(self, tr("msg_upd_title"), msg)
        elif ok:
            self.lbl_status.setText(tr("upd_applying"))
            launch_dev_restarter()
            self.accept()
            if self._on_restart_requested is not None:
                self._on_restart_requested()
        else:
            QMessageBox.warning(self, tr("msg_upd_title"), msg)
