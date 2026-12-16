# pc-assistant

Asistente personal de escritorio para Windows (bandeja del sistema + chat rápido) diseñado para mantener el PC optimizado y ayudar con tareas del sistema mediante un motor híbrido: **scripts locales seguros + IA en la nube (Gemini por defecto, multi-proveedor)**.

## Política de Autonomía
- **Automático (lista blanca segura)**: limpieza de archivos temporales y cachés seguras con antigüedad configurable.
- **Confirmación obligatoria (`dry-run` + aprobar)**: acciones con impacto (finalizar procesos, gestionar programas al inicio de Windows, organizar/mover archivos).

## Estructura del Proyecto
- `src/pc_assistant/config.py`: configuración y variables de entorno.
- `src/pc_assistant/policy.py`: motor de políticas de seguridad (`SAFE_AUTO` vs `REQUIRE_CONFIRMATION`).
- `src/pc_assistant/monitor.py`: monitoreo en tiempo real de CPU, RAM, disco y procesos pesados.
- `src/pc_assistant/cleaner.py`: limpieza segura de temporales/cachés en lista blanca.
- `src/pc_assistant/actions.py`: acciones con vista previa (`dry-run`) y confirmación explícita.
- `src/pc_assistant/cli.py`: interfaz CLI de diagnóstico y pruebas para la Fase 1.

## Uso rápido (MVP completo)
```powershell
# 1. Configura tu API key de Gemini (opcional: sin clave funciona en modo local)
Copy-Item .env.example .env
# Edita .env y añade GEMINI_API_KEY=...

# 2. Lanza la app de escritorio (bandeja del sistema + chat rápido)
.\.venv\Scripts\pc-assistant-ui.exe

# O usa el CLI
.\.venv\Scripts\pc-assistant.exe status
.\.venv\Scripts\pc-assistant.exe clean --dry-run
.\.venv\Scripts\pytest.exe -v
```
