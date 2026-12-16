"""Analizador de optimización de software y alternativas más ligeras."""

from __future__ import annotations

from dataclasses import dataclass

from pc_assistant.monitor import collect_snapshot


@dataclass(frozen=True, slots=True)
class SoftwareOptimizationTip:
    """Consejos de optimización y alternativas más ligeras para una app concreta."""

    app_label: str
    process_keywords: tuple[str, ...]
    optimizations: tuple[str, ...]
    lighter_alternatives: tuple[str, ...]


SOFTWARE_PLAYBOOK: tuple[SoftwareOptimizationTip, ...] = (
    SoftwareOptimizationTip(
        app_label="Google Chrome",
        process_keywords=("chrome.exe",),
        optimizations=(
            "Activa 'Ahorro de memoria' (Configuración > Rendimiento) en modo Moderado o Máximo.",
            "Desactiva 'Seguir ejecutando aplicaciones en segundo plano al cerrar Chrome'.",
            "Reduce extensiones pesadas y usa bloqueador ligero (uBlock Origin Lite).",
        ),
        lighter_alternatives=(
            "Brave (bloqueo nativo sin extensiones extra, menos RAM por pestaña con anuncios).",
            "Firefox con Betterfox o Microsoft Edge (pestañas inactivas muy agresivas en Windows).",
        ),
    ),
    SoftwareOptimizationTip(
        app_label="Discord",
        process_keywords=("discord.exe",),
        optimizations=(
            "Desactiva 'Aceleración de hardware' en Ajustes > Avanzado si juegas al mismo tiempo.",
            "Desactiva el Overlay en juegos (Superposición) y animaciones de emojis/GIFs automáticos.",
            "Activa 'Minimizar a la bandeja' solo si lo necesitas; ciérralo por completo cuando juegues.",
        ),
        lighter_alternatives=(
            "Discord en versión web (PWA desde el navegador): ahorra ~200-400 MB frente al cliente Electron.",
            "Vesktop (cliente ligero basado en web con mejor rendimiento en recursos).",
        ),
    ),
    SoftwareOptimizationTip(
        app_label="Dell SupportAssist",
        process_keywords=("supportassistagent.exe", "supportassist"),
        optimizations=(
            "Desactiva los escaneos automáticos en segundo plano o pon el servicio en inicio manual si solo lo usas para drivers puntuales.",
        ),
        lighter_alternatives=(
            "Windows Update + descargas manuales de drivers desde la web oficial cuando toque actualizar.",
        ),
    ),
    SoftwareOptimizationTip(
        app_label="Spotify",
        process_keywords=("spotify.exe",),
        optimizations=(
            "Desactiva 'Aceleración de hardware' y 'Abrir Spotify automáticamente al iniciar sesión'.",
        ),
        lighter_alternatives=(
            "Spotify Web Player (PWA) o reproductores nativos locales (MusicBee / foobar2000 para música local).",
        ),
    ),
    SoftwareOptimizationTip(
        app_label="Juegos (Perfil Gaming en Windows)",
        process_keywords=("steam.exe", "epicgameslauncher.exe", "riotclientservices.exe"),
        optimizations=(
            "Activa Modo de juego de Windows y cierra navegadores/Discord Electron o pon Discord en web antes de jugar.",
            "Si usas undervolt (ThrottleStop/XTU), mantenlo activo para evitar thermal throttling "
            "y limita los FPS al refresco de tu monitor para bajar calor y consumo.",
            "Desactiva superposiciones duplicadas (GeForce Experience / Discord / Steam Overlay) si no las usas.",
        ),
        lighter_alternatives=(
            "Playnite (lanzador único ligero que puede cerrar launchers en segundo plano tras jugar).",
        ),
    ),
)


def analyze_software_optimization(focus_app: str | None = "") -> str:
    """Analiza los procesos activos y devuelve recomendaciones prácticas y alternativas ligeras."""
    snap = collect_snapshot(top_n=12, cpu_interval=0.1)
    running_names = {p.name.lower() for p in snap.top_memory_processes}
    focus_lower = (focus_app or "").strip().lower()

    matched: list[SoftwareOptimizationTip] = []
    for tip in SOFTWARE_PLAYBOOK:
        if focus_lower:
            if focus_lower in tip.app_label.lower() or any(focus_lower in kw for kw in tip.process_keywords):
                matched.append(tip)
        else:
            if any(kw in name for name in running_names for kw in tip.process_keywords):
                matched.append(tip)

    if not matched:
        matched = list(SOFTWARE_PLAYBOOK[:3])

    lines = [
        f"Estado actual: CPU {snap.cpu_percent}% | RAM {snap.ram_used_gb}/{snap.ram_total_gb} GB ({snap.ram_percent}%).",
        "Recomendaciones de optimización y alternativas más ligeras:",
    ]
    for tip in matched:
        lines.append(f"\n[{tip.app_label}]")
        lines.append("  Optimizaciones:")
        for opt in tip.optimizations:
            lines.append(f"   - {opt}")
        lines.append("  Alternativas más ligeras:")
        for alt in tip.lighter_alternatives:
            lines.append(f"   - {alt}")

    return "\n".join(lines)
