"""Exámenes de integridad y mantenimiento del sistema Windows (DISM, SFC, CHKDSK) con UAC y reporte limpio."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from pc_assistant.network.monitor import CREATE_NO_WINDOW
from pc_assistant.network.optimizer import _encode_powershell_command, is_user_admin
from pc_assistant.policy import ActionPlan, PolicyEngine, RiskLevel


@dataclass(frozen=True, slots=True)
class IntegrityCheckSpec:
    """Especificación de un examen o reparación oficial de integridad en Windows."""

    key: str
    title: str
    description: str
    command: str
    modifies_system: bool
    estimated_time: str


@dataclass(slots=True)
class IntegrityRunResult:
    """Resultado estructurado de un examen de integridad."""

    check_key: str
    title: str
    success: bool
    exit_code: int
    summary: str
    raw_output: str
    duration_sec: float
    needs_reboot: bool = False


INTEGRITY_CHECKS: dict[str, IntegrityCheckSpec] = {
    "dism_check": IntegrityCheckSpec(
        key="dism_check",
        title="DISM CheckHealth",
        description="Comprobación rápida de si Windows marcó la imagen del sistema como dañada (solo lectura).",
        command="DISM /Online /Cleanup-Image /CheckHealth",
        modifies_system=False,
        estimated_time="5-15 seg",
    ),
    "dism_scan": IntegrityCheckSpec(
        key="dism_scan",
        title="DISM ScanHealth",
        description="Escaneo profundo del almacén de componentes de Windows buscando corrupciones (solo lectura).",
        command="DISM /Online /Cleanup-Image /ScanHealth",
        modifies_system=False,
        estimated_time="2-5 min",
    ),
    "chkdsk_readonly": IntegrityCheckSpec(
        key="chkdsk_readonly",
        title="CHKDSK C: (Solo lectura)",
        description="Comprueba el sistema de archivos NTFS de la unidad C: en modo solo lectura sin bloquear el disco.",
        command="chkdsk C:",
        modifies_system=False,
        estimated_time="1-3 min",
    ),
    "dism_restore": IntegrityCheckSpec(
        key="dism_restore",
        title="DISM RestoreHealth",
        description="Repara el almacén de componentes de Windows descargando archivos sanos vía Windows Update.",
        command="DISM /Online /Cleanup-Image /RestoreHealth",
        modifies_system=True,
        estimated_time="3-10 min",
    ),
    "sfc_scan": IntegrityCheckSpec(
        key="sfc_scan",
        title="SFC /scannow",
        description="Escanea todos los archivos protegidos del sistema Windows y reemplaza los corruptos.",
        command="sfc /scannow",
        modifies_system=True,
        estimated_time="3-10 min",
    ),
    "full_dism_sfc": IntegrityCheckSpec(
        key="full_dism_sfc",
        title="Reparación completa (DISM + SFC)",
        description="Ejecuta DISM RestoreHealth seguido de SFC /scannow en una sola elevación UAC.",
        command="DISM /Online /Cleanup-Image /RestoreHealth && sfc /scannow",
        modifies_system=True,
        estimated_time="6-18 min",
    ),
}


def plan_integrity_check(check_key: str) -> ActionPlan:
    """Prepara un plan con confirmación explícita y UAC antes de ejecutar un examen de integridad."""
    spec = INTEGRITY_CHECKS.get(check_key)
    if spec is None:
        raise KeyError(f"Examen de integridad desconocido: {check_key}")

    mode_label = "repara archivos del sistema" if spec.modifies_system else "solo lectura (diagnóstico)"
    return ActionPlan(
        action_type="run_integrity_check",
        risk_level=RiskLevel.REQUIRE_CONFIRMATION,
        summary=(
            f"Ejecutar '{spec.title}' ({mode_label}, ~{spec.estimated_time}). "
            "Requiere elevación Administrador (UAC)."
        ),
        affected_items=[f"Comando: {spec.command}"],
        details={
            "check_key": spec.key,
            "title": spec.title,
            "command": spec.command,
            "modifies_system": spec.modifies_system,
        },
    )


def build_confirmation_prompt(check_key: str) -> tuple[bool, str]:
    """Construye el mensaje de confirmación; devuelve (es_warning_reforzado, texto)."""
    spec = INTEGRITY_CHECKS[check_key]
    plan = plan_integrity_check(check_key)

    if not spec.modifies_system:
        body = (
            f"{plan.summary}\n\n"
            "• Modo: Solo lectura (no modifica archivos del sistema).\n"
            f"• Comando: {spec.command}\n\n"
            "¿Continuar con elevación UAC?"
        )
        return (False, body)

    notes = [
        "• Modificará archivos protegidos de Windows para reparar corrupciones.",
        "• No apagues ni reinicies el PC mientras el examen está en curso.",
    ]
    if check_key in {"dism_restore", "full_dism_sfc"}:
        notes.append("• Requiere conexión a Internet (Windows Update) para descargar archivos sanos.")
    notes.append("• Puede requerir reiniciar Windows al finalizar.")
    notes.append(f"• Duración estimada: {spec.estimated_time}")
    notes.append(f"• Comando: {spec.command}")

    body = (
        f"Vas a ejecutar '{spec.title}' con privilegios de Administrador (UAC).\n\n"
        + "\n".join(notes)
        + "\n\n¿Deseas continuar?"
    )
    return (True, body)


def clean_command_output(raw_bytes: bytes) -> str:
    """Decodifica salidas UTF-16LE (sfc), UTF-8 u OEM y limpia barras de progreso \\r."""
    if not raw_bytes:
        return ""

    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in raw_bytes[:200]:
        try:
            text = raw_bytes.decode("utf-16-le", errors="replace").lstrip("\ufeff")
        except Exception:
            text = raw_bytes.decode("utf-8", errors="replace")
    else:
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("cp850", errors="replace")

    text = text.replace("\x00", "").replace("\r\n", "\n")
    cleaned_lines: list[str] = []
    for raw_line in text.split("\n"):
        if "\r" in raw_line:
            parts = [p for p in raw_line.split("\r") if p.strip()]
            line = parts[-1] if parts else ""
        else:
            line = raw_line
        stripped = line.rstrip()
        if stripped or (cleaned_lines and cleaned_lines[-1] != ""):
            cleaned_lines.append(stripped)

    result = "\n".join(cleaned_lines).strip()
    return re.sub(r"\n{3,}", "\n\n", result)


def summarize_integrity_output(check_key: str, exit_code: int, text: str) -> tuple[str, bool]:
    """Analiza la salida de DISM, SFC o CHKDSK (ES/EN) y devuelve (resumen, needs_reboot)."""
    low = text.lower()
    needs_reboot = (
        "reinicie" in low
        or "restart" in low
        or "reboot" in low
        or "pendiente" in low and "reinicio" in low
    )

    if check_key in {"sfc_scan", "full_dism_sfc"}:
        if (
            "no encontró ninguna infracción de integridad" in low
            or "did not find any integrity violations" in low
        ):
            return ("Sistema sano: SFC no encontró infracciones de integridad.", needs_reboot)
        if (
            "encontró archivos dañados y los reparó correctamente" in low
            or "found corrupt files and successfully repaired them" in low
        ):
            return (
                "Reparado: SFC encontró archivos dañados y los reparó correctamente (se recomienda reiniciar).",
                True,
            )
        if (
            "no pudo reparar algunos" in low
            or "unable to fix some" in low
        ):
            return (
                "Atención: SFC encontró archivos dañados pero no pudo reparar algunos (ejecuta DISM RestoreHealth o reinicia).",
                True,
            )

    if check_key.startswith("dism"):
        if (
            "no se detectaron daños en el almacén de componentes" in low
            or "no component store corruption detected" in low
        ):
            return ("Almacén de componentes de Windows sano (sin corrupciones detectadas).", needs_reboot)
        if (
            "el almacén de componentes se puede reparar" in low
            or "component store is repairable" in low
        ):
            return (
                "Se detectaron daños reparables en el almacén de componentes. Ejecuta 'DISM RestoreHealth'.",
                needs_reboot,
            )
        if (
            "la operación de restauración se completó correctamente" in low
            or "the restore operation completed successfully" in low
        ):
            return ("DISM RestoreHealth completado: el almacén de componentes fue restaurado.", needs_reboot)

    if check_key == "chkdsk_readonly":
        if (
            "no se encontraron problemas" in low
            or "found no problems" in low
        ):
            return ("Disco C: sano — CHKDSK no encontró problemas en el sistema de archivos.", needs_reboot)
        if (
            "encontró errores" in low
            or "found problems" in low
            or "errors found" in low
        ):
            return (
                "Atención: CHKDSK detectó errores en el volumen C:. Revisa el informe antes de programar reparación.",
                True,
            )

    if exit_code == 0:
        return ("Examen completado correctamente (código 0).", needs_reboot)
    return (f"El examen finalizó con código {exit_code}. Revisa la salida inferior.", needs_reboot)


def execute_integrity_check(
    plan: ActionPlan,
    policy_engine: PolicyEngine,
    approved: bool = False,
    timeout: int = 1800,
) -> IntegrityRunResult:
    """Ejecuta un examen de integridad con elevación UAC puntual y captura su salida."""
    policy_engine.authorize(plan, approved=approved)
    check_key = str(plan.details["check_key"])
    spec = INTEGRITY_CHECKS[check_key]

    out_file = Path(tempfile.gettempdir()) / f"pc_assistant_integrity_{os.getpid()}_{int(time.time())}.log"
    out_file.unlink(missing_ok=True)
    out_ps = str(out_file).replace("'", "''")
    cmd_escaped = spec.command.replace("'", "''")

    ps_script = (
        f"$cmd = '{cmd_escaped}'; "
        f"$out = '{out_ps}'; "
        'cmd.exe /c "$cmd > `"$out`" 2>&1"; '
        "exit $LASTEXITCODE"
    )
    encoded = _encode_powershell_command(ps_script)

    t0 = time.perf_counter()
    try:
        if is_user_admin():
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            wrapper = (
                "$p = Start-Process powershell -Verb RunAs -PassThru -Wait -WindowStyle Hidden "
                f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}'; "
                "exit $p.ExitCode"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", wrapper],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )

        duration = round(time.perf_counter() - t0, 1)
        raw_bytes = out_file.read_bytes() if out_file.exists() else b""
        cleaned = clean_command_output(raw_bytes)
        if not cleaned and proc.returncode != 0:
            err_fallback = (proc.stderr or proc.stdout or "").strip()
            return IntegrityRunResult(
                check_key=spec.key,
                title=spec.title,
                success=False,
                exit_code=proc.returncode,
                summary=err_fallback or "Operación cancelada o denegada en UAC.",
                raw_output=err_fallback,
                duration_sec=duration,
                needs_reboot=False,
            )

        summary, needs_reboot = summarize_integrity_output(spec.key, proc.returncode, cleaned)
        return IntegrityRunResult(
            check_key=spec.key,
            title=spec.title,
            success=proc.returncode == 0,
            exit_code=proc.returncode,
            summary=summary,
            raw_output=cleaned,
            duration_sec=duration,
            needs_reboot=needs_reboot,
        )
    finally:
        out_file.unlink(missing_ok=True)
