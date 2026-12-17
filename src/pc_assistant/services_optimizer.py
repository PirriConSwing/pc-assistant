"""Optimización de servicios de Windows, telemetría, privacidad, tareas y energía con backup reversible."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import winreg

from pc_assistant.config import get_writable_data_dir
from pc_assistant.i18n import get_language
from pc_assistant.network.monitor import CREATE_NO_WINDOW, _run_powershell_json
from pc_assistant.network.optimizer import _run_elevated_powershell
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel

DEFAULT_SERVICES_BACKUP_PATH = get_writable_data_dir() / "data" / "services_backup.json"

PROTECTED_SERVICES: frozenset[str] = frozenset(
    {
        "windefend",
        "securityhealthservice",
        "sense",
        "wuauserv",
        "usosvc",
        "bits",
        "cryptsvc",
        "dhcp",
        "dnscache",
        "nlasvc",
        "netman",
        "audiosrv",
        "audioendpointbuilder",
        "rpcss",
        "dcomlaunch",
        "eventlog",
        "plugplay",
        "power",
        "schedule",
        "bfe",
        "mpssvc",
        "trustedinstaller",
    }
)


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    """Servicio de Windows gestionable desde la pestaña de optimización."""

    name: str
    label: str
    description: str
    impact: str
    safe_profile: bool


@dataclass(slots=True)
class ServiceStatus:
    """Estado actual de un servicio de Windows."""

    spec: ServiceSpec
    installed: bool
    running: bool
    start_type: str  # "Automatic" | "Manual" | "Disabled" | "No instalado"


@dataclass(frozen=True, slots=True)
class SystemTweakSpec:
    """Ajuste de privacidad, telemetría, rendimiento visual o tareas programadas."""

    key: str
    label: str
    description: str
    scope: str  # "Usuario (sin UAC)" | "Sistema (UAC)" | "Tareas (UAC)"
    requires_uac: bool
    safe_profile: bool
    reg_entries: tuple[tuple[str, str, str, int, int], ...] = ()
    scheduled_tasks: tuple[str, ...] = ()


@dataclass(slots=True)
class SystemTweakStatus:
    """Estado actual de un ajuste de sistema."""

    spec: SystemTweakSpec
    applied: bool
    detail: str


@dataclass(frozen=True, slots=True)
class PowerPlanInfo:
    """Plan de energía detectado mediante powercfg."""

    guid: str
    name: str
    active: bool


@dataclass(slots=True)
class ServicesOverviewSnapshot:
    """Foto completa de servicios, ajustes y planes de energía del equipo."""

    services: list[ServiceStatus]
    tweaks: list[SystemTweakStatus]
    power_plans: list[PowerPlanInfo]


CURATED_SERVICES: tuple[ServiceSpec, ...] = (
    ServiceSpec(
        "DiagTrack",
        "Telemetría (DiagTrack)",
        "Experiencias del usuario y telemetría conectada enviada a Microsoft.",
        "Seguro · Ahorra RAM/red",
        True,
    ),
    ServiceSpec(
        "dmwappushservice",
        "Enrutamiento Push WAP",
        "Servicio auxiliar de envío de mensajes push de telemetría.",
        "Seguro · Sin pérdida",
        True,
    ),
    ServiceSpec(
        "WerSvc",
        "Informes de Errores (WER)",
        "Recopila y envía volcados de errores de aplicaciones a Microsoft.",
        "Seguro · Ahorra disco/CPU",
        True,
    ),
    ServiceSpec(
        "MapsBroker",
        "Mapas Descargados",
        "Descarga y actualiza mapas sin conexión en segundo plano.",
        "Seguro · Ahorra RAM",
        True,
    ),
    ServiceSpec(
        "RetailDemo",
        "Modo Demostración Tienda",
        "Pensado solo para PCs de exposición en tiendas físicas.",
        "Seguro · Sin pérdida",
        True,
    ),
    ServiceSpec(
        "RemoteRegistry",
        "Registro Remoto",
        "Permite modificar el registro de Windows de forma remota.",
        "Seguro · Mejora seguridad",
        True,
    ),
    ServiceSpec(
        "Fax",
        "Servicio de Fax",
        "Envío y recepción de faxes desde Windows.",
        "Seguro · Sin pérdida",
        True,
    ),
    ServiceSpec(
        "SysMain",
        "SysMain (Superfetch)",
        "Precarga apps frecuentes en RAM; puede causar picos de disco/RAM.",
        "Opcional · Recomendado en SSD si hay picos",
        False,
    ),
    ServiceSpec(
        "WSearch",
        "Windows Search (Indexador)",
        "Indexa archivos en segundo plano (desactivarlo ralentiza búsquedas en Inicio).",
        "Opcional · Aviso: búsquedas más lentas",
        False,
    ),
    ServiceSpec(
        "XblAuthManager",
        "Xbox Live Auth Manager",
        "Autenticación de Xbox Live (necesario si usas Game Pass / Xbox App).",
        "Opcional · Aviso: Xbox / Game Pass",
        False,
    ),
    ServiceSpec(
        "XblGameSave",
        "Xbox Live Game Save",
        "Sincronización de partidas guardadas en la nube de Xbox.",
        "Opcional · Aviso: Xbox / Game Pass",
        False,
    ),
    ServiceSpec(
        "XboxNetApiSvc",
        "Xbox Live Networking",
        "Red multijugador y chat para títulos de Xbox / Microsoft Store.",
        "Opcional · Aviso: Xbox / Game Pass",
        False,
    ),
)


_TELEMETRY_TASKS: tuple[str, ...] = (
    r"\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser",
    r"\Microsoft\Windows\Application Experience\ProgramDataUpdater",
    r"\Microsoft\Windows\Customer Experience Improvement Program\Consolidator",
    r"\Microsoft\Windows\Customer Experience Improvement Program\UsbCeip",
)

SYSTEM_TWEAKS: tuple[SystemTweakSpec, ...] = (
    SystemTweakSpec(
        key="telemetry_min",
        label="Telemetría de diagnóstico al mínimo",
        description="Reduce la telemetría de Windows al nivel mínimo permitido (AllowTelemetry = 0).",
        scope="Sistema (UAC)",
        requires_uac=True,
        safe_profile=True,
        reg_entries=(
            ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 0, 1),
        ),
    ),
    SystemTweakSpec(
        key="windows_tips_ads",
        label="Sugerencias y publicidad en Windows",
        description="Desactiva sugerencias de apps, trucos en Inicio y publicidad en el sistema.",
        scope="Usuario (sin UAC)",
        requires_uac=False,
        safe_profile=True,
        reg_entries=(
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338389Enabled", 0, 1),
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338388Enabled", 0, 1),
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SystemPaneSuggestionsEnabled", 0, 1),
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SoftLandingEnabled", 0, 1),
        ),
    ),
    SystemTweakSpec(
        key="background_apps",
        label="Limitar apps UWP en segundo plano",
        description="Evita que apps de Microsoft Store sigan consumiendo CPU/RAM cuando no las usas.",
        scope="Usuario (sin UAC)",
        requires_uac=False,
        safe_profile=True,
        reg_entries=(
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", "GlobalUserDisabled", 1, 0),
        ),
    ),
    SystemTweakSpec(
        key="visual_transparency",
        label="Desactivar transparencias (Ahorro GPU/RAM)",
        description="Reduce efectos de transparencia de ventanas para ganar fluidez y bajar consumo.",
        scope="Usuario (sin UAC)",
        requires_uac=False,
        safe_profile=False,
        reg_entries=(
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0, 1),
        ),
    ),
    SystemTweakSpec(
        key="game_bar_dvr",
        label="Desactivar Game DVR en segundo plano",
        description="Desactiva la grabación continua en segundo plano de Xbox Game Bar para reducir latencia.",
        scope="Usuario (sin UAC)",
        requires_uac=False,
        safe_profile=True,
        reg_entries=(
            ("HKCU", r"System\GameConfigStore", "GameDVR_Enabled", 0, 1),
            ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0, 1),
        ),
    ),
    SystemTweakSpec(
        key="activity_history",
        label="Desactivar Historial de Actividad",
        description="Evita que Windows registre y publique tu historial de actividad y aplicaciones.",
        scope="Sistema (UAC)",
        requires_uac=True,
        safe_profile=True,
        reg_entries=(
            ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "EnableActivityFeed", 0, 1),
            ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", 0, 1),
        ),
    ),
    SystemTweakSpec(
        key="telemetry_tasks",
        label="Desactivar tareas programadas de telemetría",
        description="Deshabilita tareas de compatibilidad y CEIP en el Programador de tareas de Windows.",
        scope="Tareas (UAC)",
        requires_uac=True,
        safe_profile=True,
        scheduled_tasks=_TELEMETRY_TASKS,
    ),
)

_TWEAK_MAP: dict[str, SystemTweakSpec] = {t.key: t for t in SYSTEM_TWEAKS}
_SERVICE_MAP: dict[str, ServiceSpec] = {s.name.lower(): s for s in CURATED_SERVICES}

SERVICE_TRANSLATIONS: dict[str, dict[str, tuple[str, str, str]]] = {
    "en": {
        "diagtrack": ("Telemetry (DiagTrack)", "Connected user experiences and telemetry sent to Microsoft.", "Safe · Saves RAM/network"),
        "dmwappushservice": ("WAP Push Routing", "Auxiliary push message routing service for telemetry.", "Safe · No feature loss"),
        "wersvc": ("Error Reporting (WER)", "Collects and sends application crash dumps to Microsoft.", "Safe · Saves disk/CPU"),
        "mapsbroker": ("Downloaded Maps Manager", "Downloads and updates offline maps in the background.", "Safe · Saves RAM"),
        "retaildemo": ("Retail Demo Mode", "Intended only for store display demo PCs.", "Safe · No feature loss"),
        "remoteregistry": ("Remote Registry", "Allows remote modification of the Windows Registry.", "Safe · Improves security"),
        "fax": ("Fax Service", "Sends and receives faxes from Windows.", "Safe · No feature loss"),
        "sysmain": ("SysMain (Superfetch)", "Preloads frequent apps into RAM; may cause disk/RAM spikes.", "Optional · Good on SSD if spikes occur"),
        "wsearch": ("Windows Search (Indexer)", "Indexes files in the background (disabling slows Start searches).", "Optional · Warning: slower searches"),
        "xblauthmanager": ("Xbox Live Auth Manager", "Xbox Live authentication (required for Game Pass / Xbox App).", "Optional · Warning: Xbox / Game Pass"),
        "xblgamesave": ("Xbox Live Game Save", "Cloud save synchronization for Xbox games.", "Optional · Warning: Xbox / Game Pass"),
        "xboxnetapisvc": ("Xbox Live Networking", "Multiplayer networking and chat for Xbox / Microsoft Store titles.", "Optional · Warning: Xbox / Game Pass"),
    },
    "ca": {
        "diagtrack": ("Telemetria (DiagTrack)", "Experiències d'usuari i telemetria connectada enviada a Microsoft.", "Segur · Estalvia RAM/xarxa"),
        "dmwappushservice": ("Encaminament Push WAP", "Servei auxiliar d'enviament de missatges push de telemetria.", "Segur · Sense pèrdua"),
        "wersvc": ("Informes d'Errors (WER)", "Recull i envia bolcats d'errors d'aplicacions a Microsoft.", "Segur · Estalvia disc/CPU"),
        "mapsbroker": ("Mapes Descarregats", "Descarrega i actualitza mapes sense connexió en segon pla.", "Segur · Estalvia RAM"),
        "retaildemo": ("Mode Demostració Botiga", "Pensat només per a PCs d'exposició en botigues físiques.", "Segur · Sense pèrdua"),
        "remoteregistry": ("Registre Remot", "Permet modificar el registre de Windows de forma remota.", "Segur · Millora seguretat"),
        "fax": ("Servei de Fax", "Enviament i recepció de faxos des de Windows.", "Segur · Sense pèrdua"),
        "sysmain": ("SysMain (Superfetch)", "Precarrega apps freqüents a la RAM; pot causar pics de disc/RAM.", "Opcional · Recomanat a SSD si hi ha pics"),
        "wsearch": ("Windows Search (Indexador)", "Indexa fitxers en segon pla (desactivar-lo alenteix cerques a Inici).", "Opcional · Avís: cerques més lentes"),
        "xblauthmanager": ("Xbox Live Auth Manager", "Autenticació de Xbox Live (necessari per a Game Pass / Xbox App).", "Opcional · Avís: Xbox / Game Pass"),
        "xblgamesave": ("Xbox Live Game Save", "Sincronització de partides desades al núvol de Xbox.", "Opcional · Avís: Xbox / Game Pass"),
        "xboxnetapisvc": ("Xbox Live Networking", "Xarxa multijugador i xat per a títols de Xbox / Microsoft Store.", "Opcional · Avís: Xbox / Game Pass"),
    },
}

TWEAK_TRANSLATIONS: dict[str, dict[str, tuple[str, str, str]]] = {
    "en": {
        "telemetry_min": ("Minimal diagnostic telemetry", "Reduces Windows telemetry to the lowest allowed level (AllowTelemetry = 0).", "System (UAC)"),
        "windows_tips_ads": ("Windows tips & ads", "Disables app suggestions, Start menu tips, and promotional content.", "User (no UAC)"),
        "background_apps": ("Limit background UWP apps", "Prevents Microsoft Store apps from consuming CPU/RAM when unused.", "User (no UAC)"),
        "visual_transparency": ("Disable transparency effects", "Reduces window transparency effects to save GPU/RAM.", "User (no UAC)"),
        "game_bar_dvr": ("Disable background Game DVR", "Disables background Xbox Game Bar recording to reduce latency.", "User (no UAC)"),
        "activity_history": ("Disable Activity History", "Stops Windows from logging and publishing your activity history.", "System (UAC)"),
        "telemetry_tasks": ("Disable telemetry scheduled tasks", "Disables compatibility and CEIP tasks in Windows Task Scheduler.", "Tasks (UAC)"),
    },
    "ca": {
        "telemetry_min": ("Telemetria de diagnòstic al mínim", "Redueix la telemetria de Windows al nivell mínim permès (AllowTelemetry = 0).", "Sistema (UAC)"),
        "windows_tips_ads": ("Suggeriments i publicitat a Windows", "Desactiva suggeriments d'apps, trucs a Inici i publicitat al sistema.", "Usuari (sense UAC)"),
        "background_apps": ("Limitar apps UWP en segon pla", "Evita que apps de Microsoft Store consumeixin CPU/RAM quan no les fas servir.", "Usuari (sense UAC)"),
        "visual_transparency": ("Desactivar transparències (Estalvi GPU/RAM)", "Redueix efectes de transparència per guanyar fluïdesa i baixar consum.", "Usuari (sense UAC)"),
        "game_bar_dvr": ("Desactivar Game DVR en segon pla", "Desactiva la gravació contínua en segon pla de Xbox Game Bar.", "Usuari (sense UAC)"),
        "activity_history": ("Desactivar Historial d'Activitat", "Evita que Windows registri i publiqui el teu historial d'activitat.", "Sistema (UAC)"),
        "telemetry_tasks": ("Desactivar tasques programades de telemetria", "Deshabilita tasques de compatibilitat i CEIP al Programador de tasques.", "Tasques (UAC)"),
    },
}


def localize_service(spec: ServiceSpec) -> tuple[str, str, str]:
    """Devuelve (label, description, impact) del servicio en el idioma activo."""
    lang = get_language()
    entry = SERVICE_TRANSLATIONS.get(lang, {}).get(spec.name.lower())
    if entry:
        return entry
    return (spec.label, spec.description, spec.impact)


def localize_tweak(spec: SystemTweakSpec) -> tuple[str, str, str]:
    """Devuelve (label, description, scope) del ajuste en el idioma activo."""
    lang = get_language()
    entry = TWEAK_TRANSLATIONS.get(lang, {}).get(spec.key)
    if entry:
        return entry
    return (spec.label, spec.description, spec.scope)


def _hive_from_name(hive_name: str) -> int:
    return winreg.HKEY_LOCAL_MACHINE if hive_name == "HKLM" else winreg.HKEY_CURRENT_USER


def _read_reg_dword(hive_name: str, subkey: str, value_name: str) -> int | None:
    try:
        with winreg.OpenKey(_hive_from_name(hive_name), subkey, 0, winreg.KEY_READ) as key:
            val, _rtype = winreg.QueryValueEx(key, value_name)
            return int(val)
    except OSError:
        return None


def _write_hkcu_dword(subkey: str, value_name: str, value: int) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_DWORD, int(value))


def _save_backup(patch: dict[str, object], backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH) -> None:
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, object] = {}
    if backup_path.exists():
        try:
            existing = json.loads(backup_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}

    for section in ("services", "tweaks"):
        if section in patch and isinstance(patch[section], dict):
            cur = existing.get(section)
            merged = dict(cur) if isinstance(cur, dict) else {}
            for k, v in patch[section].items():  # type: ignore[union-attr]
                merged.setdefault(k, v)
            existing[section] = merged
    if "power_plan" in patch and "power_plan" not in existing:
        existing["power_plan"] = patch["power_plan"]

    backup_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")


def read_curated_services_status() -> list[ServiceStatus]:
    """Lee en bloque el estado y tipo de inicio de los servicios gestionados."""
    names = ",".join(f"'{s.name}'" for s in CURATED_SERVICES)
    script = (
        f"$names = @({names}); "
        "$res = foreach ($n in $names) { "
        "  $s = Get-Service -Name $n -ErrorAction SilentlyContinue; "
        "  if ($null -eq $s) { [pscustomobject]@{ Name=$n; Installed=$false; Status='Missing'; StartType='Missing' } } "
        "  else { [pscustomobject]@{ Name=$s.Name; Installed=$true; Status=[string]$s.Status; StartType=[string]$s.StartType } } "
        "}; "
        "@($res) | ConvertTo-Json -Compress"
    )
    data = _run_powershell_json(script, timeout=10)
    by_name: dict[str, dict[str, object]] = {}
    if isinstance(data, dict):
        data = [data]
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("Name"):
                by_name[str(item["Name"]).lower()] = item

    statuses: list[ServiceStatus] = []
    for spec in CURATED_SERVICES:
        info = by_name.get(spec.name.lower())
        if not info or not info.get("Installed", False):
            statuses.append(ServiceStatus(spec=spec, installed=False, running=False, start_type="No instalado"))
        else:
            running = str(info.get("Status", "")).lower() == "running"
            start_type = str(info.get("StartType") or "Manual")
            statuses.append(ServiceStatus(spec=spec, installed=True, running=running, start_type=start_type))
    return statuses


def _read_telemetry_tasks_disabled() -> tuple[bool, int, int]:
    """Comprueba cuántas tareas de telemetría están deshabilitadas."""
    clauses = []
    for full_path in _TELEMETRY_TASKS:
        folder, name = full_path.rsplit("\\", 1)
        folder_ps = folder + "\\"
        clauses.append(
            f"$t = Get-ScheduledTask -TaskPath '{folder_ps}' -TaskName '{name}' -ErrorAction SilentlyContinue; "
            "if ($t) { [string]$t.State }"
        )
    script = f"$states = @({'; '.join(clauses)}); @($states) | ConvertTo-Json -Compress"
    data = _run_powershell_json(script, timeout=10)
    if isinstance(data, str):
        states = [data]
    elif isinstance(data, list):
        states = [str(x) for x in data]
    else:
        states = []
    if not states:
        return (False, 0, 0)
    disabled_count = sum(1 for st in states if st.lower() == "disabled")
    return (disabled_count == len(states), disabled_count, len(states))


def read_system_tweaks_status() -> list[SystemTweakStatus]:
    """Evalúa el estado actual de los ajustes de privacidad, rendimiento y tareas."""
    results: list[SystemTweakStatus] = []
    for spec in SYSTEM_TWEAKS:
        if spec.scheduled_tasks:
            all_off, off_cnt, total_cnt = _read_telemetry_tasks_disabled()
            detail = (
                f"{off_cnt}/{total_cnt} tareas desactivadas"
                if total_cnt
                else "Tareas no presentes en esta edición de Windows"
            )
            results.append(SystemTweakStatus(spec=spec, applied=all_off, detail=detail))
            continue

        matches = 0
        for hive, subkey, val_name, opt_val, _def_val in spec.reg_entries:
            cur = _read_reg_dword(hive, subkey, val_name)
            if cur == opt_val:
                matches += 1
        applied = matches == len(spec.reg_entries)
        detail = "Optimizado" if applied else "Por defecto de Windows"
        results.append(SystemTweakStatus(spec=spec, applied=applied, detail=detail))
    return results


def parse_powercfg_list(output: str) -> list[PowerPlanInfo]:
    """Parsea la salida de `powercfg /list` en español o inglés."""
    plans: list[PowerPlanInfo] = []
    pattern = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\s*\(([^)]+)\)\s*(\*)?")
    for line in output.splitlines():
        m = pattern.search(line)
        if m:
            plans.append(
                PowerPlanInfo(
                    guid=m.group(1).lower(),
                    name=m.group(2).strip(),
                    active=bool(m.group(3)),
                )
            )
    return plans


def read_power_plans() -> list[PowerPlanInfo]:
    """Obtiene los planes de energía disponibles mediante powercfg /list."""
    try:
        proc = subprocess.run(
            ["powercfg", "/list"],
            capture_output=True,
            text=True,
            encoding="cp850",
            errors="replace",
            timeout=6,
            creationflags=CREATE_NO_WINDOW,
        )
        return parse_powercfg_list(proc.stdout)
    except Exception:
        return []


def collect_services_overview() -> ServicesOverviewSnapshot:
    """Recoge servicios, ajustes y planes de energía en una sola llamada."""
    return ServicesOverviewSnapshot(
        services=read_curated_services_status(),
        tweaks=read_system_tweaks_status(),
        power_plans=read_power_plans(),
    )


def plan_toggle_service(service_name: str, disable: bool) -> ActionPlan:
    """Prepara la activación o desactivación de un servicio de Windows con protección estricta."""
    key = service_name.strip().lower()
    if key in PROTECTED_SERVICES:
        return ActionPlan(
            action_type="toggle_windows_service",
            risk_level=RiskLevel.BLOCKED,
            summary=f"El servicio crítico '{service_name}' está protegido y nunca puede desactivarse.",
            affected_items=[service_name],
        )

    spec = _SERVICE_MAP.get(key)
    label = spec.label if spec else service_name
    action_word = "Desactivar" if disable else "Activar (Manual)"
    target_start = "Disabled" if disable else "Manual"
    return ActionPlan(
        action_type="toggle_windows_service",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"{action_word} el servicio '{label}' ({service_name}). Requiere UAC y guarda backup reversible.",
        affected_items=[f"{service_name} -> StartupType={target_start}"],
        details={"service_name": spec.name if spec else service_name, "disable": disable},
    )


def execute_toggle_service(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH,
) -> bool:
    """Aplica el cambio de estado de un servicio tras confirmación y guarda backup."""
    policy_engine.authorize(plan, approved=approved)
    service_name = str(plan.details["service_name"])
    disable = bool(plan.details["disable"])

    current_list = [s for s in read_curated_services_status() if s.spec.name.lower() == service_name.lower()]
    if current_list and current_list[0].installed:
        _save_backup(
            {"services": {service_name: current_list[0].start_type}},
            backup_path=backup_path,
        )

    if disable:
        cmd = (
            f"Stop-Service -Name '{service_name}' -Force -ErrorAction SilentlyContinue; "
            f"Set-Service -Name '{service_name}' -StartupType Disabled"
        )
    else:
        cmd = (
            f"Set-Service -Name '{service_name}' -StartupType Manual; "
            f"Start-Service -Name '{service_name}' -ErrorAction SilentlyContinue"
        )
    return _run_elevated_powershell(cmd)


def plan_toggle_tweak(tweak_key: str, apply_optimization: bool) -> ActionPlan:
    """Prepara la aplicación o reversión de un ajuste de privacidad/rendimiento."""
    spec = _TWEAK_MAP[tweak_key]
    action = "Aplicar optimización" if apply_optimization else "Revertir a Windows por defecto"
    uac_note = "Requiere UAC." if spec.requires_uac else "Sin elevación UAC (solo usuario)."
    return ActionPlan(
        action_type="apply_system_tweak",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"{action}: '{spec.label}'. {uac_note} Guarda backup reversible.",
        affected_items=[spec.description],
        details={"tweak_key": spec.key, "apply": apply_optimization},
    )


def _ps_tweak_commands(spec: SystemTweakSpec, apply_optimization: bool) -> list[str]:
    cmds: list[str] = []
    for hive, subkey, val_name, opt_val, def_val in spec.reg_entries:
        target_val = opt_val if apply_optimization else def_val
        ps_path = f"{hive}:\\{subkey}"
        cmds.append(
            f"if (-not (Test-Path '{ps_path}')) {{ New-Item -Path '{ps_path}' -Force | Out-Null }}; "
            f"Set-ItemProperty -Path '{ps_path}' -Name '{val_name}' -Value {target_val} -Type DWord"
        )
    for full_path in spec.scheduled_tasks:
        folder, name = full_path.rsplit("\\", 1)
        folder_ps = folder + "\\"
        verb = "Disable-ScheduledTask" if apply_optimization else "Enable-ScheduledTask"
        cmds.append(
            f"if (Get-ScheduledTask -TaskPath '{folder_ps}' -TaskName '{name}' -ErrorAction SilentlyContinue) "
            f"{{ {verb} -TaskPath '{folder_ps}' -TaskName '{name}' | Out-Null }}"
        )
    return cmds


def execute_toggle_tweak(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH,
) -> bool:
    """Aplica o revierte un ajuste tras confirmación y guarda snapshot previo."""
    policy_engine.authorize(plan, approved=approved)
    spec = _TWEAK_MAP[str(plan.details["tweak_key"])]
    apply_opt = bool(plan.details["apply"])

    if spec.reg_entries:
        prev_entries = {
            f"{h}\\{sk}\\{vn}": _read_reg_dword(h, sk, vn)
            for h, sk, vn, _ov, _dv in spec.reg_entries
        }
        _save_backup({"tweaks": {spec.key: prev_entries}}, backup_path=backup_path)
    elif spec.scheduled_tasks:
        _save_backup({"tweaks": {spec.key: "enabled_before"}}, backup_path=backup_path)

    if not spec.requires_uac:
        for _hive, subkey, val_name, opt_val, def_val in spec.reg_entries:
            _write_hkcu_dword(subkey, val_name, opt_val if apply_opt else def_val)
        return True

    cmds = _ps_tweak_commands(spec, apply_opt)
    return _run_elevated_powershell("; ".join(cmds))


def plan_safe_optimization_profile(overview: ServicesOverviewSnapshot | None = None) -> ActionPlan:
    """Prepara el perfil seguro en 1 clic (solo telemetría y servicios de impacto cero)."""
    snap = overview or collect_services_overview()
    target_services = [
        st.spec.name
        for st in snap.services
        if st.spec.safe_profile and st.installed and st.start_type.lower() != "disabled"
    ]
    target_tweaks = [
        tw.spec.key
        for tw in snap.tweaks
        if tw.spec.safe_profile and not tw.applied
    ]

    if not target_services and not target_tweaks:
        return ActionPlan(
            action_type="apply_safe_optimization_profile",
            risk_level=RiskLevel.READ_ONLY,
            summary="El perfil seguro ya está aplicado: todos los servicios de telemetría y ajustes seguros están optimizados.",
            affected_items=[],
            details={"services": [], "tweaks": []},
        )

    items = [f"Desactivar servicio seguro: {name}" for name in target_services] + [
        f"Aplicar ajuste seguro: {_TWEAK_MAP[k].label}" for k in target_tweaks
    ]
    return ActionPlan(
        action_type="apply_safe_optimization_profile",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=(
            f"Aplicar perfil seguro ({len(target_services)} servicio(s) y {len(target_tweaks)} ajuste(s) sin pérdida de funciones). "
            "Requiere UAC y guarda backup reversible."
        ),
        affected_items=items,
        details={"services": target_services, "tweaks": target_tweaks},
    )


def execute_safe_optimization_profile(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH,
) -> bool:
    """Ejecuta en una sola elevación UAC todos los cambios del perfil seguro."""
    policy_engine.authorize(plan, approved=approved)
    srv_names: list[str] = list(plan.details.get("services") or [])
    tweak_keys: list[str] = list(plan.details.get("tweaks") or [])
    if not srv_names and not tweak_keys:
        return True

    # Guardar backup previo
    current_srvs = {s.spec.name.lower(): s.start_type for s in read_curated_services_status()}
    srv_backup = {name: current_srvs.get(name.lower(), "Manual") for name in srv_names}
    tweak_backup: dict[str, object] = {}
    for tk in tweak_keys:
        spec = _TWEAK_MAP[tk]
        if spec.reg_entries:
            tweak_backup[tk] = {f"{h}\\{sk}\\{vn}": _read_reg_dword(h, sk, vn) for h, sk, vn, _o, _d in spec.reg_entries}
        else:
            tweak_backup[tk] = "enabled_before"
    _save_backup({"services": srv_backup, "tweaks": tweak_backup}, backup_path=backup_path)

    # Aplicar ajustes HKCU directamente sin UAC
    elevated_cmds: list[str] = []
    for name in srv_names:
        elevated_cmds.append(
            f"Stop-Service -Name '{name}' -Force -ErrorAction SilentlyContinue; "
            f"Set-Service -Name '{name}' -StartupType Disabled"
        )
    for tk in tweak_keys:
        spec = _TWEAK_MAP[tk]
        if not spec.requires_uac:
            for _h, subkey, val_name, opt_val, _def_val in spec.reg_entries:
                _write_hkcu_dword(subkey, val_name, opt_val)
        else:
            elevated_cmds.extend(_ps_tweak_commands(spec, True))

    if not elevated_cmds:
        return True
    return _run_elevated_powershell("; ".join(elevated_cmds), timeout=45)


def plan_set_power_plan(guid: str, plan_name: str, previous_guid: str = "") -> ActionPlan:
    """Prepara el cambio de plan de energía de Windows con backup del plan previo."""
    return ActionPlan(
        action_type="set_power_plan",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=f"Activar plan de energía '{plan_name}'. Guarda backup del plan anterior.",
        affected_items=[f"powercfg /setactive {guid}"],
        details={"guid": guid, "name": plan_name, "previous_guid": previous_guid},
    )


def execute_set_power_plan(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH,
) -> bool:
    """Cambia el plan de energía activo tras confirmación."""
    policy_engine.authorize(plan, approved=approved)
    guid = str(plan.details["guid"])
    prev = str(plan.details.get("previous_guid") or "")
    if prev:
        _save_backup({"power_plan": prev}, backup_path=backup_path)
    proc = subprocess.run(
        ["powercfg", "/setactive", guid],
        capture_output=True,
        text=True,
        timeout=8,
        creationflags=CREATE_NO_WINDOW,
    )
    return proc.returncode == 0


def plan_restore_services_backup(backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH) -> ActionPlan:
    """Prepara la restauración de servicios, ajustes y plan de energía desde el backup JSON."""
    if not backup_path.exists():
        return ActionPlan(
            action_type="restore_services_backup",
            risk_level=RiskLevel.READ_ONLY,
            summary="No existe ningún backup previo de servicios/ajustes para restaurar.",
            affected_items=[],
            details={},
        )

    data = json.loads(backup_path.read_text(encoding="utf-8"))
    items: list[str] = []
    if data.get("services"):
        items.append(f"Restaurar {len(data['services'])} servicio(s) de Windows")
    if data.get("tweaks"):
        items.append(f"Restaurar {len(data['tweaks'])} ajuste(s) de sistema/privacidad")
    if data.get("power_plan"):
        items.append(f"Restaurar plan de energía previo ({data['power_plan']})")

    if not items:
        return ActionPlan(
            action_type="restore_services_backup",
            risk_level=RiskLevel.READ_ONLY,
            summary="El archivo de backup está vacío; no hay cambios pendientes que restaurar.",
            affected_items=[],
            details={},
        )

    return ActionPlan(
        action_type="restore_services_backup",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary="Restaurar servicios y ajustes previos desde backup (puede requerir UAC).",
        affected_items=items,
        details={"backup": data},
    )


def execute_restore_services_backup(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
) -> bool:
    """Restaura servicios, ajustes y plan de energía tras confirmación."""
    policy_engine.authorize(plan, approved=approved)
    data = plan.details.get("backup", {})
    elevated_cmds: list[str] = []

    for srv_name, start_type in (data.get("services") or {}).items():
        target = str(start_type) if str(start_type) in {"Automatic", "Manual", "Disabled"} else "Manual"
        elevated_cmds.append(f"Set-Service -Name '{srv_name}' -StartupType {target}")

    for tk in (data.get("tweaks") or {}).keys():
        spec = _TWEAK_MAP.get(str(tk))
        if not spec:
            continue
        if not spec.requires_uac:
            for _h, subkey, val_name, _opt_val, def_val in spec.reg_entries:
                _write_hkcu_dword(subkey, val_name, def_val)
        else:
            elevated_cmds.extend(_ps_tweak_commands(spec, False))

    prev_power = str(data.get("power_plan") or "").strip()
    if prev_power:
        subprocess.run(
            ["powercfg", "/setactive", prev_power],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=CREATE_NO_WINDOW,
        )

    if not elevated_cmds:
        return True
    return _run_elevated_powershell("; ".join(elevated_cmds), timeout=45)
