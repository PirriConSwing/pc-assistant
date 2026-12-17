# AGENTS.md — pc-assistant

Reglas específicas de este repositorio (complementan el `AGENTS.md` global del orquestador).

## Entorno y Verificación
- Python 3.12 en `.venv` (`f:\AI Projects\pc-assistant\.venv\Scripts\python.exe`).
- Ejecutar siempre la suite completa en modo headless antes de cerrar cambios:
  `$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\pytest.exe -v`
- Prohibido trackear o exponer `.env` (claves API) y `data/` (alias, backups locales).

## Seguridad y `PolicyEngine`
- Toda acción con impacto (cambiar DNS, optimizar NIC, inicio de Windows, finalizar procesos, organizar archivos, bloquear dispositivos) debe pasar por `PolicyEngine` (`src/pc_assistant/policy.py`) con `dry-run` + confirmación explícita y backup reversible en `data/`.
- Mantener protegidos los procesos críticos de Windows y de undervolt/estabilidad térmica (`ThrottleStop.exe`, `XtuService.exe`, `MSIAfterburner.exe`, `RTSS.exe`, `FanControl.exe`).
- Credenciales de router (v0.3b+) únicamente en Windows Credential Manager (`keyring`), nunca en texto plano.

## Reglas de Windows en este Equipo
- La app corre como usuario estándar (`IS_ADMIN=False`): usar elevación UAC puntual (`Start-Process powershell -Verb RunAs`) solo tras confirmación del usuario.
- El sistema operativo está en español: usar PowerShell estructurado con `ConvertTo-Json` (evitar regex rígidas en inglés) y tratar el Wi-Fi apagado como estado controlado sin lanzar excepciones.

## UI (`PySide6`) e IA
- Mantener la estética morado oscuro (`#120d1d` / `#1d1430`) + naranja claro (`#ffb36b`) con bordes redondeados.
- Ejecutar operaciones lentas (red, ping, escaneos, speedtest, IA) en `QThread` workers para no bloquear la interfaz.
- Exponer nuevas capacidades a Gemini en `src/pc_assistant/ai/tools.py` usando `propose_*` para cualquier acción con impacto y respetar el contrato `RouterAdapter` para integraciones de router.

## Releases y Documentación
- Antes de publicar cualquier nuevo tag de release (`v*`), actualizar `README.md` (en sus 3 secciones: `EN / ES / CA`) con las nuevas pestañas, funciones, temas o atajos incorporados.
