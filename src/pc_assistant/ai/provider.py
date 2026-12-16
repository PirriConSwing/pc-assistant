"""Adaptadores multi-proveedor de IA (Gemini, OpenAI, Claude, Groq, OpenRouter, DeepSeek, Ollama y Custom)."""

from __future__ import annotations

from typing import Protocol

import requests

from pc_assistant.ai.tools import AssistantToolkit
from pc_assistant.config import Settings
from pc_assistant.i18n import get_language

PROVIDER_PRESETS: dict[str, list[str]] = {
    "gemini": ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"],
    "openai": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
    "claude": ["claude-3-5-haiku-latest", "claude-3-7-sonnet-latest"],
    "groq": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768"],
    "openrouter": [
        "google/gemini-2.0-flash-exp:free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "openai/gpt-4o-mini",
    ],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "ollama": ["llama3.2", "qwen2.5:7b", "mistral"],
    "custom": ["local-model"],
}

PROVIDER_DEFAULT_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "ollama": "http://localhost:11434/v1",
    "custom": "http://localhost:1234/v1",
}


def build_system_prompt() -> str:
    """Construye el system prompt respetando el idioma activo (es/en/ca)."""
    lang = get_language()
    if lang == "en":
        lang_line = "Respond in clear English, using clean Markdown (headings, lists, bold, and tables)."
    elif lang == "ca":
        lang_line = "Respon en català clar i natural, utilitzant Markdown net (títols, llistes, negretes i taules quan ajudin)."
    else:
        lang_line = "Responde en español, usando Markdown limpio (títulos, listas, negritas y tablas cuando ayuden)."
    return (
        "Eres PC Assistant, un asistente personal experto en optimización, diagnóstico y "
        f"automatización de PCs con Windows. {lang_line}\n"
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
                system_instruction=build_system_prompt(),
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
        try:
            response = chat.send_message(message)
        except Exception:
            self._chat = None
            raise
        return (response.text or "").strip() or "No recibí respuesta textual del modelo."


class OpenAIProvider:
    """Proveedor compatible con OpenAI Chat Completions (OpenAI, Groq, OpenRouter, DeepSeek, Ollama y Custom)."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        require_api_key: bool = True,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self.base_url = (base_url or "https://api.openai.com/v1").strip().rstrip("/")
        self.require_api_key = require_api_key

    def is_configured(self) -> bool:
        if not self.require_api_key:
            return bool(self.base_url and self.model)
        return bool(self.api_key)

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str:
        system_context = (
            f"{build_system_prompt()}\n\n[Estado actual del PC]\n{toolkit.get_system_status(top_n=6)}"
        )
        messages = [{"role": "system", "content": system_context}]
        for role, text in history[-8:]:
            messages.append({"role": "user" if role == "user" else "assistant", "content": text})
        messages.append({"role": "user", "content": message})

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json={"model": self.model, "messages": messages, "temperature": 0.3},
            timeout=35,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            return "No recibí respuesta textual del modelo."
        return str(choices[0]["message"]["content"]).strip()


class ClaudeProvider:
    """Proveedor ligero para Anthropic Claude Messages API vía HTTP."""

    def __init__(self, api_key: str, model: str = "claude-3-5-haiku-latest") -> None:
        self.api_key = api_key.strip()
        self.model = model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate_reply(
        self,
        message: str,
        history: list[tuple[str, str]],
        toolkit: AssistantToolkit,
    ) -> str:
        system_context = (
            f"{build_system_prompt()}\n\n[Estado actual del PC]\n{toolkit.get_system_status(top_n=6)}"
        )
        messages = []
        for role, text in history[-8:]:
            messages.append({"role": "user" if role == "user" else "assistant", "content": text})
        messages.append({"role": "user", "content": message})

        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "max_tokens": 4096,
                "system": system_context,
                "messages": messages,
            },
            timeout=35,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content") or []
        texts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(texts).strip() or "No recibí respuesta textual de Claude."


class UnconfiguredProvider:
    """Proveedor de respaldo cuando el proveedor seleccionado no es válido."""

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


def get_provider_api_key(settings: Settings) -> str:
    """Devuelve la clave API correspondiente al proveedor activo."""
    key_map = {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "claude": settings.anthropic_api_key,
        "groq": settings.groq_api_key,
        "openrouter": settings.openrouter_api_key,
        "deepseek": settings.deepseek_api_key,
        "custom": settings.custom_api_key,
        "ollama": "",
    }
    return key_map.get(settings.ai_provider, "").strip()


def discover_available_models(settings: Settings, query_remote: bool = False) -> list[str]:
    """Devuelve los modelos disponibles para el proveedor activo (con descubrimiento remoto opcional)."""
    presets = list(PROVIDER_PRESETS.get(settings.ai_provider, ["gemini-3.5-flash-lite"]))
    discovered: list[str] = []

    if query_remote and settings.ai_provider == "gemini" and settings.gemini_api_key.strip():
        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key.strip())
            for m in client.models.list():
                name = str(getattr(m, "name", "") or "").replace("models/", "")
                methods = getattr(m, "supported_actions", None) or []
                if "gemini" in name.lower() and (not methods or "generateContent" in methods):
                    discovered.append(name)
                if len(discovered) >= 12:
                    break
        except Exception:
            discovered = []

    combined: list[str] = []
    for candidate in [settings.ai_model, *discovered, *presets]:
        c = candidate.strip()
        if c and c not in combined:
            combined.append(c)
    return combined


def build_provider(settings: Settings) -> AIProvider:
    """Fábrica multi-proveedor controlada por AI_PROVIDER y AI_BASE_URL en .env."""
    prov = settings.ai_provider
    if prov == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.ai_model)
    if prov == "claude":
        return ClaudeProvider(api_key=settings.anthropic_api_key, model=settings.ai_model)
    if prov in {"openai", "groq", "openrouter", "deepseek", "ollama", "custom"}:
        base_url = settings.ai_base_url.strip() or PROVIDER_DEFAULT_BASE_URLS.get(
            prov, "https://api.openai.com/v1"
        )
        require_key = prov not in {"ollama", "custom"}
        return OpenAIProvider(
            api_key=get_provider_api_key(settings),
            model=settings.ai_model,
            base_url=base_url,
            require_api_key=require_key,
        )
    return UnconfiguredProvider(prov, "Proveedor desconocido.")


def test_ai_connection(settings: Settings) -> tuple[bool, str]:
    """Prueba la conexión real al proveedor configurado y traduce errores frecuentes."""
    provider = build_provider(settings)
    if not provider.is_configured():
        return False, "Falta la API Key para este proveedor (o la Base URL)."

    try:
        if isinstance(provider, GeminiProvider):
            client = provider._get_client()
            resp = client.models.generate_content(model=provider.model, contents="Responde solo: OK")
            if (resp.text or "").strip():
                return True, f"Conexión OK con Gemini ({provider.model})."
            return False, "Gemini respondió vacío."

        if isinstance(provider, OpenAIProvider):
            headers = {"Content-Type": "application/json"}
            if provider.api_key:
                headers["Authorization"] = f"Bearer {provider.api_key}"
            resp = requests.post(
                f"{provider.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": provider.model,
                    "messages": [{"role": "user", "content": "Reply OK"}],
                    "max_tokens": 8,
                },
                timeout=12,
            )
            resp.raise_for_status()
            return True, f"Conexión OK con {settings.ai_provider} ({provider.model})."

        if isinstance(provider, ClaudeProvider):
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": provider.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": provider.model,
                    "max_tokens": 8,
                    "messages": [{"role": "user", "content": "Reply OK"}],
                },
                timeout=12,
            )
            resp.raise_for_status()
            return True, f"Conexión OK con Claude ({provider.model})."

        return False, "Proveedor no soportado."
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        if code in (401, 403):
            return False, f"Error de permisos/clave ({code}): revisa que tu API Key sea válida y tenga cuota."
        if code == 404:
            return False, f"Modelo o URL no encontrada (404): verifica el nombre del modelo '{settings.ai_model}'."
        return False, f"Error HTTP {code} al conectar con {settings.ai_provider}."
    except requests.ConnectionError:
        return False, f"No se pudo conectar con el servidor ({settings.ai_base_url or settings.ai_provider})."
    except requests.Timeout:
        return False, "Tiempo de espera agotado al conectar con el proveedor."
    except Exception as exc:
        return False, f"Error al probar conexión: {exc}"
