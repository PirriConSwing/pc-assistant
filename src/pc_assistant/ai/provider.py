"""Adaptadores multi-proveedor de IA (Gemini por defecto; extensible a OpenAI/Claude)."""

from __future__ import annotations

from typing import Protocol

from pc_assistant.ai.tools import AssistantToolkit
from pc_assistant.config import Settings

SYSTEM_PROMPT = (
    "Eres PC Assistant, un asistente personal experto en optimización, diagnóstico y "
    "automatización de PCs con Windows. Responde en español, de forma directa, clara y práctica.\n"
    "Reglas estrictas:\n"
    "1. Usa las herramientas disponibles para leer métricas reales antes de diagnosticar.\n"
    "2. Cuando el usuario pregunte cómo optimizar apps (juegos, Discord, Chrome, etc.) o busque "
    "alternativas más ligeras, llama a get_software_optimization_advice y personaliza la respuesta "
    "según los procesos reales del equipo.\n"
    "3. Nunca inventes métricas ni afirmes haber ejecutado acciones que no devolvieron confirmación.\n"
    "4. Para tareas seguras de temporales usa preview_safe_cleanup o run_safe_cleanup.\n"
    "5. Para acciones con impacto (organizar archivos, cerrar procesos, activar/desactivar inicio de Windows) "
    "usa siempre propose_*; el usuario confirmará en pantalla.\n"
    "6. Respeta procesos críticos de Windows y herramientas de undervolt/estabilidad térmica "
    "(ThrottleStop, XTU, MSI Afterburner, FanControl)."
)


class AIProvider(Protocol):
    """Interfaz común para cualquier proveedor de IA."""

    def is_configured(self) -> bool: ...

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str: ...


class GeminiProvider:
    """Proveedor oficial de Google Gemini usando google-genai con Automatic Function Calling."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self.api_key = api_key.strip()
        self.model = model
        self._client: object | None = None
        self._chat: object | None = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get_client(self):
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _get_chat(self, toolkit: AssistantToolkit):
        if self._chat is None:
            from google.genai import types

            client = self._get_client()
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=toolkit.as_callables(),
                temperature=0.3,
            )
            self._chat = client.chats.create(model=self.model, config=config)
        return self._chat

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str:
        chat = self._get_chat(toolkit)
        response = chat.send_message(message)
        return (response.text or "").strip() or "No recibí respuesta textual del modelo."


class UnconfiguredProvider:
    """Proveedor de respaldo cuando el proveedor seleccionado aún no tiene adaptador o clave."""

    def __init__(self, provider_name: str, reason: str) -> None:
        self.provider_name = provider_name
        self.reason = reason

    def is_configured(self) -> bool:
        return False

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str:
        raise RuntimeError(f"Proveedor '{self.provider_name}' no disponible: {self.reason}")


def build_provider(settings: Settings) -> AIProvider:
    """Fábrica multi-proveedor controlada por AI_PROVIDER en .env."""
    if settings.ai_provider == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.ai_model)
    if settings.ai_provider == "openai":
        return UnconfiguredProvider(
            "openai",
            "Adaptador OpenAI preparado en configuración; añade soporte openai SDK si decides cambiar desde Gemini.",
        )
    if settings.ai_provider == "claude":
        return UnconfiguredProvider(
            "claude",
            "Adaptador Claude preparado en configuración; añade soporte anthropic SDK si decides cambiar desde Gemini.",
        )
    return UnconfiguredProvider(settings.ai_provider, "Proveedor desconocido.")
