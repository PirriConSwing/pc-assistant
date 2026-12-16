"""Motor híbrido de conversación: comandos locales instantáneos + IA en la nube."""

from __future__ import annotations

from pc_assistant.ai.provider import AIProvider, build_provider
from pc_assistant.ai.tools import AssistantToolkit
from pc_assistant.chat_local import ChatResponse, handle_local_message
from pc_assistant.config import Settings
from pc_assistant.policy import PolicyEngine

EXACT_LOCAL_COMMANDS = {"ayuda", "help", "?"}


class HybridAssistantEngine:
    """Combina ejecución local determinista con razonamiento y tool calling de IA."""

    def __init__(
        self,
        settings: Settings,
        policy: PolicyEngine,
        provider: AIProvider | None = None,
    ) -> None:
        self.settings = settings
        self.policy = policy
        self.provider = provider or build_provider(settings)
        self.toolkit = AssistantToolkit(settings=settings, policy=policy)
        self.history: list[tuple[str, str]] = []

    def is_ai_ready(self) -> bool:
        """Indica si el proveedor de IA en la nube está configurado con API key."""
        return self.provider.is_configured()

    def reconfigure(self, settings: Settings) -> None:
        """Recarga proveedor, modelo y herramientas en caliente sin reiniciar la app."""
        self.settings = settings
        self.provider = build_provider(settings)
        self.toolkit = AssistantToolkit(settings=settings, policy=self.policy)
        self.history.clear()

    def ask(self, message: str) -> ChatResponse:
        """Procesa una consulta usando fast-path local o el proveedor de IA configurado."""
        raw = message.strip()
        lower = raw.lower()
        if not raw:
            return ChatResponse(text="Escribe un comando o pregunta sobre tu PC.")

        # Fast-path local para ayuda o comandos explícitos de organizar
        if lower in EXACT_LOCAL_COMMANDS or lower.startswith("organizar ") or lower.startswith("organize "):
            return handle_local_message(raw, settings=self.settings, policy=self.policy)

        # Si el proveedor de IA está configurado, usamos razonamiento + tool calling
        if self.provider.is_configured():
            self.toolkit.reset_turn()
            try:
                reply_text = self.provider.generate_reply(
                    message=raw,
                    history=self.history,
                    toolkit=self.toolkit,
                )
                self.history.append(("user", raw))
                self.history.append(("assistant", reply_text))
                return ChatResponse(text=reply_text, pending_plan=self.toolkit.pending_plan)
            except Exception as exc:
                fallback = handle_local_message(raw, settings=self.settings, policy=self.policy)
                return ChatResponse(
                    text=f"[Aviso IA: {exc}]\n\nRespuesta local:\n{fallback.text}",
                    pending_plan=fallback.pending_plan,
                )

        # Modo híbrido sin API key: funciona al 100% con el motor local
        local_res = handle_local_message(raw, settings=self.settings, policy=self.policy)
        if local_res.text.startswith("No reconocí el comando local"):
            return ChatResponse(
                text=(
                    f"{local_res.text}\n\n"
                    "Consejo: añade tu GEMINI_API_KEY en el archivo .env para activar "
                    "conversación libre y diagnóstico inteligente con Gemini."
                )
            )
        return local_res
