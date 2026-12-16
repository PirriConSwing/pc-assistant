"""Workers en segundo plano (QThread) para mantener la UI siempre fluida."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from pc_assistant.ai.engine import HybridAssistantEngine
from pc_assistant.chat_local import ChatResponse
from pc_assistant.cleaner import CleanupResult, execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.config import Settings
from pc_assistant.monitor import SystemSnapshot, collect_snapshot
from pc_assistant.policy import PolicyEngine


class MetricsWorker(QThread):
    """Recoge una instantánea del sistema sin bloquear el hilo de interfaz."""

    finished_snapshot = Signal(object)
    failed = Signal(str)

    def __init__(self, settings: Settings, top_n: int = 8) -> None:
        super().__init__()
        self._settings = settings
        self._top_n = top_n

    def run(self) -> None:
        try:
            snap: SystemSnapshot = collect_snapshot(
                settings=self._settings,
                top_n=self._top_n,
                cpu_interval=0.2,
            )
            self.finished_snapshot.emit(snap)
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class CleanupWorker(QThread):
    """Ejecuta escaneo o limpieza segura de temporales en segundo plano."""

    finished_cleanup = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        settings: Settings,
        policy: PolicyEngine,
        dry_run: bool = True,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._policy = policy
        self._dry_run = dry_run

    def run(self) -> None:
        try:
            plan = plan_safe_cleanup(min_age_hours=self._settings.safe_temp_min_age_hours)
            res: CleanupResult = execute_safe_cleanup(
                plan,
                policy_engine=self._policy,
                dry_run=self._dry_run,
            )
            self.finished_cleanup.emit(res)
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))


class ChatWorker(QThread):
    """Procesa mensajes del chat rápido usando el motor híbrido sin congelar la ventana."""

    finished_reply = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        message: str,
        engine: HybridAssistantEngine,
    ) -> None:
        super().__init__()
        self._message = message
        self._engine = engine

    def run(self) -> None:
        try:
            reply: ChatResponse = self._engine.ask(self._message)
            self.finished_reply.emit(reply)
        except Exception as exc:  # pragma: no cover - defensive UI guard
            self.failed.emit(str(exc))
