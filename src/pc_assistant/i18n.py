"""Paquete de internacionalización (i18n) con detección automática de idioma (ES / EN)."""

from __future__ import annotations

import locale

SUPPORTED_LANGUAGES = ("es", "en", "ca")

TRANSLATIONS: dict[str, dict[str, str]] = {
    "es": {
        "window_title": "PC Assistant — Optimizador y Asistente Personal",
        "tab_dashboard": "Panel del Sistema",
        "tab_startup": "Inicio de Windows",
        "tab_network": "Red",
        "tab_chat": "Chat Rápido",
        "btn_env_ok": "✓ Entorno",
        "btn_env_warn": "⚠ Entorno",
        "btn_specs": "ℹ Mi PC",
        "btn_ai_plan": "Plan IA",
        "btn_ai_activate": "⚡ Activar Plan IA",
        "badge_no_ai": "⚠ Sin IA configurada",
        "btn_refresh": "Actualizar",
        "btn_dry_clean": "Vista previa limpieza",
        "btn_clean": "Limpiar temporales",
        "btn_optimize": "Optimizar apps y sugerencias",
        "top_procs_title": "Top procesos por consumo de RAM",
        "startup_info": "Activa o desactiva aplicaciones del inicio de Windows una por una (cambio seguro y reversible, sincronizado con el Administrador de tareas).",
        "btn_reload_startup": "Recargar lista",
        "lbl_model": "Modelo IA:",
        "btn_config_ai": "Configurar IA / Plan",
        "btn_config_ai_short": "⚙ IA",
        "btn_clear_chat": "Limpiar chat",
        "btn_send": "Enviar",
        "chat_placeholder": "Escribe tu pregunta o comando aquí...",
        "net_adapter": "Adaptador de red:",
        "net_detect": "↻ Detectar",
        "net_analyze": "Analizar red",
        "net_speedtest": "Medir velocidad",
        "net_open_router": "Abrir panel del router",
        "net_config_router": "Configurar router",
        "net_config_router_ok": "Router configurado ✓",
        "net_sub_procs": "Tráfico y Procesos",
        "net_sub_devices": "Dispositivos LAN",
        "net_sub_opt": "Wi-Fi y Optimizaciones",
        "net_scan_lan": "Escanear red local",
        "net_scan_wifi_dns": "Analizar Wi-Fi y DNS",
        "net_dns_cf": "Aplicar DNS Cloudflare (1.1.1.1)",
        "net_gaming_nic": "Optimizar tarjeta de red (Gaming)",
        "net_flush_dns": "Vaciar caché DNS",
        "net_restore": "Restaurar backup",
        "tab_integrity": "Integridad Windows",
        "int_dism_check": "DISM CheckHealth",
        "int_dism_scan": "DISM ScanHealth",
        "int_chkdsk": "CHKDSK C: (Solo lectura)",
        "int_dism_restore": "DISM RestoreHealth",
        "int_sfc": "SFC /scannow",
        "int_full_repair": "Reparación completa (DISM + SFC)",
        "int_copy_log": "Copiar informe",
        "int_clear_log": "Limpiar salida",
        "tab_services": "Servicios y Optimización",
        "srv_analyze": "Analizar servicios y ajustes",
        "srv_apply_safe": "Aplicar perfil seguro (1 clic)",
        "srv_restore": "Restaurar backup",
        "srv_sub_services": "Servicios de Windows (Telemetría y Bloat)",
        "srv_sub_tweaks": "Privacidad, Rendimiento y Tareas",
        "srv_power_apply": "Aplicar plan",
        "ready": "Listo.",
    },
    "en": {
        "window_title": "PC Assistant — Optimizer & Personal Assistant",
        "tab_dashboard": "System Dashboard",
        "tab_startup": "Windows Startup",
        "tab_network": "Network",
        "tab_chat": "Quick Chat",
        "btn_env_ok": "✓ Environment",
        "btn_env_warn": "⚠ Environment",
        "btn_specs": "ℹ My PC",
        "btn_ai_plan": "AI Plan",
        "btn_ai_activate": "⚡ Enable AI Plan",
        "badge_no_ai": "⚠ No AI configured",
        "btn_refresh": "Refresh",
        "btn_dry_clean": "Cleanup preview",
        "btn_clean": "Clean temp files",
        "btn_optimize": "Optimize apps & tips",
        "top_procs_title": "Top processes by RAM usage",
        "startup_info": "Enable or disable Windows startup apps one by one (safe and reversible, synced with Task Manager).",
        "btn_reload_startup": "Reload list",
        "lbl_model": "AI Model:",
        "btn_config_ai": "Configure AI / Plan",
        "btn_config_ai_short": "⚙ AI",
        "btn_clear_chat": "Clear chat",
        "btn_send": "Send",
        "chat_placeholder": "Type your question or command here...",
        "net_adapter": "Network adapter:",
        "net_detect": "↻ Detect",
        "net_analyze": "Analyze network",
        "net_speedtest": "Speed test",
        "net_open_router": "Open router panel",
        "net_config_router": "Configure router",
        "net_config_router_ok": "Router configured ✓",
        "net_sub_procs": "Traffic & Processes",
        "net_sub_devices": "LAN Devices",
        "net_sub_opt": "Wi-Fi & Optimizations",
        "net_scan_lan": "Scan local network",
        "net_scan_wifi_dns": "Analyze Wi-Fi & DNS",
        "net_dns_cf": "Apply Cloudflare DNS (1.1.1.1)",
        "net_gaming_nic": "Optimize Network Card (Gaming)",
        "net_flush_dns": "Flush DNS cache",
        "net_restore": "Restore backup",
        "tab_integrity": "Windows Integrity",
        "int_dism_check": "DISM CheckHealth",
        "int_dism_scan": "DISM ScanHealth",
        "int_chkdsk": "CHKDSK C: (Read-only)",
        "int_dism_restore": "DISM RestoreHealth",
        "int_sfc": "SFC /scannow",
        "int_full_repair": "Full Repair (DISM + SFC)",
        "int_copy_log": "Copy report",
        "int_clear_log": "Clear output",
        "tab_services": "Services & Tweaks",
        "srv_analyze": "Scan services & tweaks",
        "srv_apply_safe": "Apply safe profile (1-click)",
        "srv_restore": "Restore backup",
        "srv_sub_services": "Windows Services (Telemetry & Bloat)",
        "srv_sub_tweaks": "Privacy, Performance & Tasks",
        "srv_power_apply": "Apply plan",
        "ready": "Ready.",
    },
    "ca": {
        "window_title": "PC Assistant — Optimitzador i Assistent Personal",
        "tab_dashboard": "Tauler del Sistema",
        "tab_startup": "Inici de Windows",
        "tab_network": "Xarxa",
        "tab_chat": "Xat Ràpid",
        "btn_env_ok": "✓ Entorn",
        "btn_env_warn": "⚠ Entorn",
        "btn_specs": "ℹ El meu PC",
        "btn_ai_plan": "Pla IA",
        "btn_ai_activate": "⚡ Activar Pla IA",
        "badge_no_ai": "⚠ Sense IA configurada",
        "btn_refresh": "Actualitzar",
        "btn_dry_clean": "Vista prèvia neteja",
        "btn_clean": "Netejar temporals",
        "btn_optimize": "Optimitzar apps i consells",
        "top_procs_title": "Top processos per consum de RAM",
        "startup_info": "Activa o desactiva aplicacions de l'inici de Windows una per una (canvi segur i reversible, sincronitzat amb l'Administrador de tasques).",
        "btn_reload_startup": "Recarregar llista",
        "lbl_model": "Model IA:",
        "btn_config_ai": "Configurar IA / Pla",
        "btn_config_ai_short": "⚙ IA",
        "btn_clear_chat": "Netejar xat",
        "btn_send": "Enviar",
        "chat_placeholder": "Escriu la teva pregunta o comanda aquí...",
        "net_adapter": "Adaptador de xarxa:",
        "net_detect": "↻ Detectar",
        "net_analyze": "Analitzar xarxa",
        "net_speedtest": "Mesurar velocitat",
        "net_open_router": "Obrir panell del router",
        "net_config_router": "Configurar router",
        "net_config_router_ok": "Router configurat ✓",
        "net_sub_procs": "Trànsit i Processos",
        "net_sub_devices": "Dispositius LAN",
        "net_sub_opt": "Wi-Fi i Optimitzacions",
        "net_scan_lan": "Escanejar xarxa local",
        "net_scan_wifi_dns": "Analitzar Wi-Fi i DNS",
        "net_dns_cf": "Aplicar DNS Cloudflare (1.1.1.1)",
        "net_gaming_nic": "Optimitzar targeta de xarxa (Gaming)",
        "net_flush_dns": "Buidar memòria cau DNS",
        "net_restore": "Restaurar còpia",
        "tab_integrity": "Integritat Windows",
        "int_dism_check": "DISM CheckHealth",
        "int_dism_scan": "DISM ScanHealth",
        "int_chkdsk": "CHKDSK C: (Només lectura)",
        "int_dism_restore": "DISM RestoreHealth",
        "int_sfc": "SFC /scannow",
        "int_full_repair": "Reparació completa (DISM + SFC)",
        "int_copy_log": "Copiar informe",
        "int_clear_log": "Netejar sortida",
        "tab_services": "Serveis i Optimització",
        "srv_analyze": "Analitzar serveis i ajustos",
        "srv_apply_safe": "Aplicar perfil segur (1 clic)",
        "srv_restore": "Restaurar còpia",
        "srv_sub_services": "Serveis de Windows (Telemetria i Bloat)",
        "srv_sub_tweaks": "Privacitat, Rendiment i Tasques",
        "srv_power_apply": "Aplicar pla",
        "ready": "Llest.",
    },
}

_CURRENT_LANG = "es"


def detect_system_language() -> str:
    """Detecta el idioma del sistema operativo ('es', 'en' o 'ca')."""
    try:
        loc, _ = locale.getlocale()
        if loc:
            low = loc.lower()
            if low.startswith("ca") or "catalan" in low:
                return "ca"
            if low.startswith("es"):
                return "es"
            if low.startswith("en"):
                return "en"
    except Exception:
        pass
    return "es"


def resolve_language(setting: str) -> str:
    """Resuelve 'auto', 'es' o 'en' a un código de idioma soportado."""
    clean = (setting or "auto").strip().lower()
    if clean == "auto":
        return detect_system_language()
    return clean if clean in SUPPORTED_LANGUAGES else "es"


def set_language(lang: str) -> str:
    """Fija el idioma activo de la interfaz y devuelve el código aplicado."""
    global _CURRENT_LANG
    resolved = resolve_language(lang)
    _CURRENT_LANG = resolved
    return _CURRENT_LANG


def get_language() -> str:
    """Devuelve el idioma activo actual ('es' o 'en')."""
    return _CURRENT_LANG


def tr(key: str, **kwargs: object) -> str:
    """Traduce una clave al idioma activo."""
    table = TRANSLATIONS.get(_CURRENT_LANG, TRANSLATIONS["es"])
    template = table.get(key) or TRANSLATIONS["es"].get(key) or key
    return template.format(**kwargs) if kwargs else template
