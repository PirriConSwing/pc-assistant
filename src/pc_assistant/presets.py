"""Motor de presets de optimización (integrados, personalizados y asistente IA/local)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import uuid

import psutil

from pc_assistant.ai.provider import AIProvider, build_provider
from pc_assistant.ai.tools import AssistantToolkit
from pc_assistant.cleaner import execute_safe_cleanup, plan_safe_cleanup
from pc_assistant.config import Settings, get_writable_data_dir
from pc_assistant.i18n import get_language
from pc_assistant.network.monitor import CREATE_NO_WINDOW
from pc_assistant.network.optimizer import (
    _run_elevated_powershell,
    execute_nic_gaming_optimization,
    plan_nic_gaming_optimization,
)
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel
from pc_assistant.services_optimizer import (
    CURATED_SERVICES,
    DEFAULT_SERVICES_BACKUP_PATH,
    PROTECTED_SERVICES,
    SYSTEM_TWEAKS,
    PowerPlanInfo,
    ServicesOverviewSnapshot,
    _ps_tweak_commands,
    _read_reg_dword,
    _save_backup,
    _write_hkcu_dword,
    collect_services_overview,
    read_curated_services_status,
    read_power_plans,
)

DEFAULT_PRESETS_PATH = get_writable_data_dir() / "data" / "presets.json"
VALID_POWER_PREFS: tuple[str, ...] = ("keep", "balanced", "high_performance", "power_saver")

_CANONICAL_SERVICES: dict[str, str] = {s.name.lower(): s.name for s in CURATED_SERVICES}
_TWEAK_MAP = {t.key: t for t in SYSTEM_TWEAKS}
_SAFE_SERVICE_NAMES: list[str] = [s.name for s in CURATED_SERVICES if s.safe_profile]
_SAFE_TWEAK_KEYS: list[str] = [t.key for t in SYSTEM_TWEAKS if t.safe_profile]
_ALL_TWEAK_KEYS: list[str] = [t.key for t in SYSTEM_TWEAKS]
_XBOX_SERVICES: list[str] = ["XblAuthManager", "XblGameSave", "XboxNetApiSvc"]


@dataclass(slots=True)
class OptimizationPreset:
    """Perfil declarativo de optimización de Windows, energía y red."""

    id: str
    name: str
    description: str
    builtin: bool = False
    disable_services: list[str] = field(default_factory=list)
    apply_tweaks: list[str] = field(default_factory=list)
    power_preference: str = "keep"
    gaming_nic: bool = False
    clean_temp: bool = False
    rationale: str = ""


@dataclass(slots=True)
class PresetExecutionReport:
    """Resumen del resultado tras aplicar un preset."""

    ok: bool
    services_count: int
    tweaks_count: int
    power_plan_name: str
    nic_applied: bool
    temp_freed_mb: float
    message: str


BUILTIN_PRESETS: tuple[OptimizationPreset, ...] = (
    OptimizationPreset(
        id="balanced_daily",
        name="Equilibrado / Diario",
        description="Reduce telemetría y servicios innecesarios sin perder funciones de Windows, Xbox ni búsqueda.",
        builtin=True,
        disable_services=list(_SAFE_SERVICE_NAMES),
        apply_tweaks=list(_SAFE_TWEAK_KEYS),
        power_preference="balanced",
        gaming_nic=False,
        clean_temp=False,
        rationale="Ideal para uso diario: mantiene Xbox, búsqueda rápida y efectos visuales.",
    ),
    OptimizationPreset(
        id="gaming_competitive",
        name="Gaming Competitivo",
        description="Prioriza latencia baja y FPS: desactiva Game DVR, apps en segundo plano, ahorro NIC y activa Alto rendimiento.",
        builtin=True,
        disable_services=list(_SAFE_SERVICE_NAMES),
        apply_tweaks=list(_SAFE_TWEAK_KEYS),
        power_preference="high_performance",
        gaming_nic=True,
        clean_temp=True,
        rationale="Elimina picos de ping en Ethernet y procesos en segundo plano sin romper Xbox/Game Pass.",
    ),
    OptimizationPreset(
        id="privacy_quiet",
        name="Privacidad y Silencio",
        description="Minimiza telemetría, tareas programadas CEIP, historial de actividad, sugerencias y anuncios.",
        builtin=True,
        disable_services=list(_SAFE_SERVICE_NAMES),
        apply_tweaks=list(_SAFE_TWEAK_KEYS),
        power_preference="balanced",
        gaming_nic=False,
        clean_temp=True,
        rationale="Enfocado en privacidad y menos ruido de Windows en segundo plano.",
    ),
    OptimizationPreset(
        id="max_performance_light",
        name="Rendimiento Máximo / PC Modesto",
        description="Exprime RAM, CPU y GPU desactivando transparencias, SysMain, servicios Xbox y temporales.",
        builtin=True,
        disable_services=list(_SAFE_SERVICE_NAMES) + ["SysMain"] + list(_XBOX_SERVICES),
        apply_tweaks=list(_ALL_TWEAK_KEYS),
        power_preference="high_performance",
        gaming_nic=True,
        clean_temp=True,
        rationale="Máximo ahorro de recursos para equipos modestos o que no usan Xbox ni transparencias.",
    ),
)

BUILTIN_PRESET_TRANSLATIONS: dict[str, dict[str, tuple[str, str, str]]] = {
    "en": {
        "balanced_daily": (
            "Balanced / Daily",
            "Reduces telemetry and bloat without losing Windows features, Xbox, or Search.",
            "Ideal for everyday use: keeps Xbox, fast Search, and visual effects.",
        ),
        "gaming_competitive": (
            "Competitive Gaming",
            "Prioritizes low latency and FPS: disables Game DVR, background UWP apps, NIC power saving, and sets High Performance.",
            "Removes Ethernet ping spikes and background noise without breaking Xbox / Game Pass.",
        ),
        "privacy_quiet": (
            "Privacy & Quiet",
            "Minimizes telemetry, CEIP scheduled tasks, activity history, suggestions, and ads.",
            "Focused on privacy and fewer background Windows tasks.",
        ),
        "max_performance_light": (
            "Max Performance / Light PC",
            "Maximizes RAM, CPU, and GPU by disabling transparency, SysMain, Xbox services, and temp files.",
            "Maximum resource savings for modest PCs or users who do not use Xbox or transparency.",
        ),
    },
    "ca": {
        "balanced_daily": (
            "Equilibrat / Diari",
            "Redueix telemetria i serveis innecessaris sense perdre funcions de Windows, Xbox ni cerca.",
            "Ideal per a ús diari: manté Xbox, cerca ràpida i efectes visuals.",
        ),
        "gaming_competitive": (
            "Gaming Competitiu",
            "Prioritza latència baixa i FPS: desactiva Game DVR, apps en segon pla, estalvi NIC i activa Alt rendiment.",
            "Elimina pics de ping a Ethernet i soroll en segon pla sense trencar Xbox / Game Pass.",
        ),
        "privacy_quiet": (
            "Privacitat i Silenci",
            "Minimitza telemetria, tasques programades CEIP, historial d'activitat, suggeriments i anuncis.",
            "Enfocat en privacitat i menys tasques de Windows en segon pla.",
        ),
        "max_performance_light": (
            "Rendiment Màxim / PC Modest",
            "Exprimeix RAM, CPU i GPU desactivant transparències, SysMain, serveis Xbox i temporals.",
            "Màxim estalvi de recursos per a equips modestos o sense Xbox ni transparències.",
        ),
    },
}


def localize_preset(preset: OptimizationPreset) -> tuple[str, str, str]:
    """Devuelve (nombre, descripción, explicación) localizados para presets integrados o tal cual si es custom."""
    if not preset.builtin:
        return preset.name, preset.description, preset.rationale
    lang = get_language()
    tr_map = BUILTIN_PRESET_TRANSLATIONS.get(lang, {})
    return tr_map.get(preset.id, (preset.name, preset.description, preset.rationale))


def sanitize_preset_dict(raw: dict[str, object], builtin: bool = False) -> OptimizationPreset:
    """Valida y sanea un diccionario de preset garantizando lista blanca y 0 servicios protegidos."""
    raw_services = raw.get("disable_services") or []
    clean_services: list[str] = []
    seen_srv: set[str] = set()
    if isinstance(raw_services, (list, tuple)):
        for item in raw_services:
            key = str(item).strip().lower()
            if not key or key in PROTECTED_SERVICES:
                continue
            canonical = _CANONICAL_SERVICES.get(key)
            if canonical and key not in seen_srv:
                seen_srv.add(key)
                clean_services.append(canonical)

    raw_tweaks = raw.get("apply_tweaks") or []
    clean_tweaks: list[str] = []
    seen_tw: set[str] = set()
    if isinstance(raw_tweaks, (list, tuple)):
        for item in raw_tweaks:
            key = str(item).strip()
            if key in _TWEAK_MAP and key not in seen_tw:
                seen_tw.add(key)
                clean_tweaks.append(key)

    power_pref = str(raw.get("power_preference") or "keep").strip().lower()
    if power_pref not in VALID_POWER_PREFS:
        power_pref = "keep"

    preset_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(raw.get("id") or "")).strip("_")
    if not preset_id:
        preset_id = f"custom_{uuid.uuid4().hex[:8]}"

    name = str(raw.get("name") or "").strip()[:80] or "Preset personalizado"
    description = str(raw.get("description") or "").strip()[:240]
    rationale = str(raw.get("rationale") or "").strip()[:300]

    return OptimizationPreset(
        id=preset_id,
        name=name,
        description=description,
        builtin=builtin,
        disable_services=clean_services,
        apply_tweaks=clean_tweaks,
        power_preference=power_pref,
        gaming_nic=bool(raw.get("gaming_nic", False)),
        clean_temp=bool(raw.get("clean_temp", False)),
        rationale=rationale,
    )


def load_custom_presets(presets_path: Path = DEFAULT_PRESETS_PATH) -> list[OptimizationPreset]:
    """Carga presets personalizados desde JSON validando cada entrada."""
    if not presets_path.exists():
        return []
    try:
        payload = json.loads(presets_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    return [sanitize_preset_dict(item, builtin=False) for item in payload if isinstance(item, dict)]


def save_custom_presets(
    presets: list[OptimizationPreset],
    presets_path: Path = DEFAULT_PRESETS_PATH,
) -> None:
    """Guarda la lista de presets personalizados en JSON."""
    presets_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = []
    for p in presets:
        clean = sanitize_preset_dict(asdict(p), builtin=False)
        serializable.append(asdict(clean))
    presets_path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")


def list_all_presets(presets_path: Path = DEFAULT_PRESETS_PATH) -> list[OptimizationPreset]:
    """Devuelve los presets integrados seguidos de los personalizados."""
    return list(BUILTIN_PRESETS) + load_custom_presets(presets_path=presets_path)


def upsert_custom_preset(
    preset: OptimizationPreset,
    presets_path: Path = DEFAULT_PRESETS_PATH,
) -> OptimizationPreset:
    """Inserta o actualiza un preset personalizado por id."""
    clean = sanitize_preset_dict(asdict(preset), builtin=False)
    items = load_custom_presets(presets_path=presets_path)
    replaced = False
    for idx, existing in enumerate(items):
        if existing.id == clean.id:
            items[idx] = clean
            replaced = True
            break
    if not replaced:
        items.append(clean)
    save_custom_presets(items, presets_path=presets_path)
    return clean


def rename_custom_preset(
    preset_id: str,
    new_name: str,
    presets_path: Path = DEFAULT_PRESETS_PATH,
) -> bool:
    """Renombra un preset personalizado existente."""
    clean_name = new_name.strip()[:80]
    if not clean_name:
        return False
    items = load_custom_presets(presets_path=presets_path)
    for item in items:
        if item.id == preset_id:
            item.name = clean_name
            save_custom_presets(items, presets_path=presets_path)
            return True
    return False


def delete_custom_preset(
    preset_id: str,
    presets_path: Path = DEFAULT_PRESETS_PATH,
) -> bool:
    """Elimina un preset personalizado por id."""
    items = load_custom_presets(presets_path=presets_path)
    remaining = [p for p in items if p.id != preset_id]
    if len(remaining) == len(items):
        return False
    save_custom_presets(remaining, presets_path=presets_path)
    return True


def duplicate_preset(
    source: OptimizationPreset,
    new_name: str,
    presets_path: Path = DEFAULT_PRESETS_PATH,
) -> OptimizationPreset:
    """Crea una copia editable personalizada de cualquier preset."""
    copy_dict = asdict(source)
    copy_dict["id"] = f"custom_{uuid.uuid4().hex[:8]}"
    copy_dict["name"] = new_name.strip()[:80] or f"{source.name} (Copy)"
    copy_dict["builtin"] = False
    return upsert_custom_preset(sanitize_preset_dict(copy_dict, builtin=False), presets_path=presets_path)


def generate_preset_local(answers: dict[str, object]) -> OptimizationPreset:
    """Genera un preset personalizado determinista en Python sin red ni API key."""
    usage = str(answers.get("usage") or "mixed").strip().lower()
    form_factor = str(answers.get("form_factor") or "desktop").strip().lower()
    uses_xbox = bool(answers.get("uses_xbox", True))
    uses_search = bool(answers.get("uses_search", True))
    keep_visuals = bool(answers.get("keep_visuals", True))
    notes = str(answers.get("notes") or "").strip().lower()

    services = list(_SAFE_SERVICE_NAMES)
    tweaks = list(_SAFE_TWEAK_KEYS)

    if not uses_xbox and "xbox" not in notes and "game pass" not in notes:
        services.extend(_XBOX_SERVICES)
    if not uses_search:
        services.append("WSearch")
    if usage in {"gaming", "creative"} or "ram" in notes or "fps" in notes or "modest" in notes:
        services.append("SysMain")
    if not keep_visuals or "fps" in notes or "transparen" in notes:
        tweaks.append("visual_transparency")

    if form_factor == "laptop":
        power_pref = "high_performance" if (usage == "gaming" and "bater" not in notes and "battery" not in notes) else "balanced"
        if "bater" in notes or "battery" in notes or "ahorro" in notes:
            power_pref = "power_saver"
    else:
        power_pref = "high_performance" if usage in {"gaming", "creative"} else "balanced"

    gaming_nic = usage == "gaming" or "ping" in notes or "latencia" in notes or "latency" in notes
    clean_temp = True

    lang = get_language()
    usage_labels = {
        "es": {"gaming": "Gaming", "work": "Trabajo/Estudio", "creative": "Edición/Creación", "mixed": "Uso Mixto"},
        "en": {"gaming": "Gaming", "work": "Work/Study", "creative": "Editing/Creation", "mixed": "Mixed Use"},
        "ca": {"gaming": "Gaming", "work": "Feina/Estudi", "creative": "Edició/Creació", "mixed": "Ús Mixt"},
    }
    u_lbl = usage_labels.get(lang, usage_labels["es"]).get(usage, usage)

    if lang == "en":
        name = f"My {u_lbl} Preset"
        desc = f"Custom profile generated for {u_lbl.lower()} ({'laptop' if form_factor == 'laptop' else 'desktop'})."
        rationale = (
            f"Safe telemetry disabled; Xbox {'kept' if uses_xbox else 'disabled'}; "
            f"Search {'kept' if uses_search else 'disabled'}; "
            f"power plan '{power_pref}'."
        )
    elif lang == "ca":
        name = f"El meu Preset {u_lbl}"
        desc = f"Perfil personalitzat generat per a {u_lbl.lower()} ({'portàtil' if form_factor == 'laptop' else 'sobretaula'})."
        rationale = (
            f"Telemetria segura desactivada; Xbox {'mantingut' if uses_xbox else 'desactivat'}; "
            f"Cerca {'mantinguda' if uses_search else 'desactivada'}; "
            f"pla d'energia '{power_pref}'."
        )
    else:
        name = f"Mi Preset {u_lbl}"
        desc = f"Perfil personalizado generado para {u_lbl.lower()} ({'portátil' if form_factor == 'laptop' else 'sobremesa'})."
        rationale = (
            f"Telemetría segura desactivada; Xbox {'mantenido' if uses_xbox else 'desactivado'}; "
            f"Búsqueda {'mantenida' if uses_search else 'desactivada'}; "
            f"plan de energía '{power_pref}'."
        )

    return sanitize_preset_dict(
        {
            "id": f"custom_{uuid.uuid4().hex[:8]}",
            "name": name,
            "description": desc,
            "disable_services": services,
            "apply_tweaks": tweaks,
            "power_preference": power_pref,
            "gaming_nic": gaming_nic,
            "clean_temp": clean_temp,
            "rationale": rationale,
        },
        builtin=False,
    )


def _extract_json_block(text: str) -> dict[str, object] | None:
    """Extrae el primer objeto JSON válido de una respuesta de texto IA."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def generate_preset_with_ai(
    answers: dict[str, object],
    settings: Settings,
    policy: PolicyEngine,
    provider: AIProvider | None = None,
) -> tuple[OptimizationPreset, bool]:
    """Genera un preset con IA si está configurada; si falla o no hay API key, usa motor local."""
    active_provider = provider or build_provider(settings)
    if not active_provider.is_configured():
        return generate_preset_local(answers), False

    lang = get_language()
    ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
    cores = os.cpu_count() or 4
    allowed_srvs = ", ".join(s.name for s in CURATED_SERVICES)
    allowed_tweaks = ", ".join(t.key for t in SYSTEM_TWEAKS)

    prompt = (
        "Generate a Windows optimization preset as STRICT JSON ONLY (no markdown prose outside JSON). "
        f"Language for name/description/rationale: {lang}.\n"
        f"PC specs: {ram_gb} GB RAM, {cores} logical CPUs.\n"
        f"User answers: {json.dumps(answers, ensure_ascii=False)}\n"
        f"Allowed disable_services: [{allowed_srvs}]\n"
        f"Allowed apply_tweaks: [{allowed_tweaks}]\n"
        f"Allowed power_preference: {list(VALID_POWER_PREFS)}\n"
        'Return JSON keys: "name", "description", "rationale", "disable_services" (array), '
        '"apply_tweaks" (array), "power_preference" (string), "gaming_nic" (bool), "clean_temp" (bool).'
    )

    try:
        toolkit = AssistantToolkit(settings=settings, policy=policy)
        reply = active_provider.generate_reply(message=prompt, history=[], toolkit=toolkit)
        parsed = _extract_json_block(reply)
        if not parsed:
            return generate_preset_local(answers), False
        parsed["id"] = f"custom_{uuid.uuid4().hex[:8]}"
        return sanitize_preset_dict(parsed, builtin=False), True
    except Exception:
        return generate_preset_local(answers), False


def _match_power_plan(plans: list[PowerPlanInfo], preference: str) -> PowerPlanInfo | None:
    """Busca el plan de energía instalado que mejor coincide con la preferencia."""
    if preference == "keep" or not plans:
        return None
    keywords: dict[str, tuple[str, ...]] = {
        "balanced": ("equilibrado", "balanced"),
        "high_performance": ("alto rendimiento", "high performance", "ultimate", "máximo rendimiento"),
        "power_saver": ("economizador", "power saver", "ahorro"),
    }
    targets = keywords.get(preference, ())
    for plan in plans:
        low = plan.name.lower()
        if any(kw in low for kw in targets):
            return plan
    return None


def _detect_power_preference(plans: list[PowerPlanInfo]) -> str:
    """Traduce el plan de energía activo del equipo a la preferencia declarativa."""
    active = next((p for p in plans if p.active), None)
    if active is None:
        return "keep"
    low = active.name.lower()
    if any(kw in low for kw in ("alto rendimiento", "high performance", "ultimate", "máximo rendimiento")):
        return "high_performance"
    if any(kw in low for kw in ("economizador", "power saver", "ahorro")):
        return "power_saver"
    if any(kw in low for kw in ("equilibrado", "balanced")):
        return "balanced"
    return "keep"


def capture_current_state_as_preset(
    overview: ServicesOverviewSnapshot | None = None,
    name: str = "",
) -> OptimizationPreset:
    """Captura los servicios desactivados, ajustes activos y plan de energía actual como preset."""
    snap = overview or collect_services_overview()
    disabled_services = [
        st.spec.name
        for st in snap.services
        if st.installed and st.start_type.lower() == "disabled"
    ]
    applied_tweaks = [tw.spec.key for tw in snap.tweaks if tw.applied]
    power_pref = _detect_power_preference(snap.power_plans)

    lang = get_language()
    default_names = {
        "es": "Estado actual de mi PC",
        "en": "My Current PC State",
        "ca": "Estat actual del meu PC",
    }
    default_descs = {
        "es": "Perfil capturado desde los servicios, ajustes y plan de energía activos actualmente.",
        "en": "Profile captured from your currently active services, tweaks, and power plan.",
        "ca": "Perfil capturat des dels serveis, ajustos i pla d'energia actius actualment.",
    }
    chosen_name = name.strip() or default_names.get(lang, default_names["es"])
    chosen_desc = default_descs.get(lang, default_descs["es"])

    return sanitize_preset_dict(
        {
            "id": f"custom_{uuid.uuid4().hex[:8]}",
            "name": chosen_name,
            "description": chosen_desc,
            "disable_services": disabled_services,
            "apply_tweaks": applied_tweaks,
            "power_preference": power_pref,
            "gaming_nic": False,
            "clean_temp": False,
            "rationale": chosen_desc,
        },
        builtin=False,
    )


def plan_apply_preset(
    preset: OptimizationPreset,
    overview: ServicesOverviewSnapshot | None = None,
) -> ActionPlan:
    """Construye la vista previa confirmable antes de aplicar un preset."""
    snap = overview or collect_services_overview()
    installed_map = {s.spec.name.lower(): s for s in snap.services}
    tweak_map = {t.spec.key: t for t in snap.tweaks}

    target_services = [
        installed_map[srv.lower()].spec.name
        for srv in preset.disable_services
        if srv.lower() in installed_map
        and installed_map[srv.lower()].installed
        and installed_map[srv.lower()].start_type.lower() != "disabled"
    ]
    target_tweaks = [
        tk for tk in preset.apply_tweaks if tk in tweak_map and not tweak_map[tk].applied
    ]
    target_power = _match_power_plan(snap.power_plans, preset.power_preference)
    power_guid = target_power.guid if (target_power and not target_power.active) else ""
    power_name = target_power.name if (target_power and not target_power.active) else ""
    prev_power = next((p.guid for p in snap.power_plans if p.active), "")

    name, _desc, _rat = localize_preset(preset)
    items: list[str] = [f"Desactivar servicio: {s}" for s in target_services]
    items.extend(f"Aplicar ajuste: {_TWEAK_MAP[k].label}" for k in target_tweaks)
    if power_guid:
        items.append(f"Activar plan de energía: {power_name}")
    if preset.gaming_nic:
        items.append("Aplicar perfil Gaming en tarjeta de red (si procede)")
    if preset.clean_temp:
        items.append("Limpiar archivos temporales seguros (>24h)")

    return ActionPlan(
        action_type="apply_optimization_preset",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=(
            f"Aplicar preset '{name}': {len(target_services)} servicio(s), "
            f"{len(target_tweaks)} ajuste(s)"
            + (f", plan '{power_name}'" if power_name else "")
            + (" + Gaming NIC" if preset.gaming_nic else "")
            + (" + temporales" if preset.clean_temp else "")
            + ". Guarda backup reversible."
        ),
        affected_items=items or [f"Preset '{name}' (ya optimizado)"],
        details={
            "preset_id": preset.id,
            "preset_name": name,
            "services": target_services,
            "tweaks": target_tweaks,
            "power_guid": power_guid,
            "power_name": power_name,
            "previous_power_guid": prev_power,
            "gaming_nic": preset.gaming_nic,
            "clean_temp": preset.clean_temp,
        },
    )


def execute_apply_preset(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    backup_path: Path = DEFAULT_SERVICES_BACKUP_PATH,
) -> PresetExecutionReport:
    """Ejecuta un preset confirmado usando Python puro para HKCU/temporales y una sola UAC si hace falta."""
    policy_engine.authorize(plan, approved=approved)
    srv_names: list[str] = list(plan.details.get("services") or [])
    tweak_keys: list[str] = list(plan.details.get("tweaks") or [])
    power_guid = str(plan.details.get("power_guid") or "")
    power_name = str(plan.details.get("power_name") or "")
    prev_power = str(plan.details.get("previous_power_guid") or "")
    want_nic = bool(plan.details.get("gaming_nic", False))
    want_clean = bool(plan.details.get("clean_temp", False))

    backup_payload: dict[str, object] = {}
    if srv_names:
        current_srvs = {s.spec.name.lower(): s.start_type for s in read_curated_services_status()}
        backup_payload["services"] = {n: current_srvs.get(n.lower(), "Manual") for n in srv_names}
    if tweak_keys:
        tw_bk: dict[str, object] = {}
        for tk in tweak_keys:
            spec = _TWEAK_MAP[tk]
            if spec.reg_entries:
                tw_bk[tk] = {f"{h}\\{sk}\\{vn}": _read_reg_dword(h, sk, vn) for h, sk, vn, _o, _d in spec.reg_entries}
            else:
                tw_bk[tk] = "enabled_before"
        backup_payload["tweaks"] = tw_bk
    if power_guid and prev_power:
        backup_payload["power_plan"] = prev_power
    if backup_payload:
        _save_backup(backup_payload, backup_path=backup_path)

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

    ok = True
    if elevated_cmds:
        ok = _run_elevated_powershell("; ".join(elevated_cmds), timeout=45)

    if ok and power_guid:
        try:
            proc = subprocess.run(
                ["powercfg", "/setactive", power_guid],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=CREATE_NO_WINDOW,
            )
            if proc.returncode != 0:
                power_name = ""
        except Exception:
            power_name = ""

    nic_applied = False
    if ok and want_nic:
        try:
            nic_plan = plan_nic_gaming_optimization()
            if nic_plan.risk_level == RiskLevel.REQUIRE_CONFIRMATION:
                nic_applied = execute_nic_gaming_optimization(nic_plan, policy_engine, approved=True)
        except Exception:
            nic_applied = False

    freed_mb = 0.0
    if ok and want_clean:
        try:
            clean_plan = plan_safe_cleanup()
            if clean_plan.affected_items:
                res = execute_safe_cleanup(clean_plan, policy_engine, dry_run=False, approved=True)
                freed_mb = round(res.bytes_freed / (1024**2), 2)
        except Exception:
            freed_mb = 0.0

    return PresetExecutionReport(
        ok=ok,
        services_count=len(srv_names),
        tweaks_count=len(tweak_keys),
        power_plan_name=power_name,
        nic_applied=nic_applied,
        temp_freed_mb=freed_mb,
        message="OK" if ok else "Error UAC",
    )
