"""Comprobación y actualización automática en 1 clic desde GitHub Releases (Portable y Dev)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Callable
import zipfile

import requests

from pc_assistant import __version__
from pc_assistant.config import get_app_dir

GITHUB_REPO = "PirriConSwing/pc-assistant"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


@dataclass(slots=True)
class UpdateInfo:
    """Información sobre la versión publicada en GitHub Releases."""

    current_version: str
    latest_version: str
    has_update: bool
    release_url: str
    download_url: str
    asset_name: str
    notes: str


def parse_semver(version_str: str) -> tuple[int, int, int]:
    """Convierte 'v0.11.0' o '0.10.0' en tupla comparable (0, 11, 0)."""
    clean = (version_str or "").strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", clean)[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def is_newer_version(latest: str, current: str = __version__) -> bool:
    """Indica si `latest` es estrictamente mayor que `current`."""
    return parse_semver(latest) > parse_semver(current)


def check_for_updates(
    current_version: str = __version__,
    timeout: float = 4.0,
) -> UpdateInfo | None:
    """Consulta el último Release de GitHub; devuelve None silenciosamente si no hay red."""
    try:
        resp = requests.get(
            RELEASES_API_URL,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "PC-Assistant-Updater"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
    except Exception:
        return None

    tag = str(data.get("tag_name") or "").strip()
    latest = tag.lstrip("vV") or current_version
    release_url = str(data.get("html_url") or RELEASES_PAGE_URL)
    notes = str(data.get("body") or "").strip()

    download_url = ""
    asset_name = ""
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if name.lower().endswith(".zip"):
            asset_name = name
            download_url = str(asset.get("browser_download_url") or "")
            break

    return UpdateInfo(
        current_version=current_version.lstrip("vV"),
        latest_version=latest,
        has_update=is_newer_version(latest, current_version),
        release_url=release_url,
        download_url=download_url,
        asset_name=asset_name,
        notes=notes,
    )


def download_update_zip(
    download_url: str,
    dest_path: Path,
    progress_cb: Callable[[int], None] | None = None,
    timeout: float = 60.0,
) -> Path:
    """Descarga el ZIP portable en `dest_path` reportando progreso 0..100 y verifica integridad."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(download_url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length") or 0)
        downloaded = 0
        with dest_path.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                fh.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total > 0:
                    progress_cb(min(99, int(downloaded * 100 / total)))

    if not zipfile.is_zipfile(dest_path):
        dest_path.unlink(missing_ok=True)
        raise ValueError("El archivo descargado no es un ZIP válido.")
    if progress_cb:
        progress_cb(100)
    return dest_path


def build_portable_updater_script(
    zip_path: Path,
    app_dir: Path,
    exe_name: str = "PC-Assistant.exe",
    pid: int = 0,
) -> str:
    """Genera un script PowerShell que reemplaza los binarios preservando .env y data/."""
    zip_ps = str(zip_path).replace("'", "''")
    app_ps = str(app_dir).replace("'", "''")
    exe_ps = exe_name.replace("'", "''")
    stage_dir = str(Path(tempfile.gettempdir()) / f"pc_assistant_stage_{pid or os.getpid()}").replace("'", "''")
    log_ps = str(Path(tempfile.gettempdir()) / "pc_assistant_update.log").replace("'", "''")

    return (
        "$ErrorActionPreference = 'Stop'\n"
        f"$logFile = '{log_ps}'\n"
        "try {\n"
        f"  $targetPid = {int(pid)}\n"
        "  if ($targetPid -gt 0) {\n"
        "    for ($i = 0; $i -lt 32; $i++) {\n"
        "      if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) { break }\n"
        "      Start-Sleep -Milliseconds 250\n"
        "    }\n"
        "    if (Get-Process -Id $targetPid -ErrorAction SilentlyContinue) {\n"
        "      Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue\n"
        "      Start-Sleep -Milliseconds 500\n"
        "    }\n"
        "  }\n"
        f"  $zip = '{zip_ps}'\n"
        f"  $stage = '{stage_dir}'\n"
        f"  $appDir = '{app_ps}'\n"
        "  Get-Process -Name 'PC-Assistant' -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($appDir, [System.StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -ErrorAction SilentlyContinue\n"
        "  Start-Sleep -Milliseconds 600\n"
        "  if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }\n"
        "  Expand-Archive -Path $zip -DestinationPath $stage -Force\n"
        "  $inner = Join-Path $stage 'PC-Assistant'\n"
        "  $src = if (Test-Path $inner) { $inner } else { $stage }\n"
        "  # Preservar .env y data/ del usuario\n"
        "  Get-ChildItem -Path $src -Force | Where-Object { $_.Name -notin @('.env', 'data') } | ForEach-Object {\n"
        "    $dest = Join-Path $appDir $_.Name\n"
        "    if ($_.PSIsContainer) {\n"
        "      for ($try = 0; $try -lt 6; $try++) {\n"
        "        try {\n"
        "          if (Test-Path $dest) { Remove-Item -Path $dest -Recurse -Force }\n"
        "          Copy-Item -Path $_.FullName -Destination $dest -Recurse -Force\n"
        "          break\n"
        "        } catch {\n"
        "          if ($try -eq 5) { throw }\n"
        "          Start-Sleep -Milliseconds 500\n"
        "        }\n"
        "      }\n"
        "    } else {\n"
        "      for ($try = 0; $try -lt 6; $try++) {\n"
        "        try {\n"
        "          Copy-Item -Path $_.FullName -Destination $dest -Force\n"
        "          break\n"
        "        } catch {\n"
        "          if ($try -eq 5) { throw }\n"
        "          Start-Sleep -Milliseconds 500\n"
        "        }\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "  Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue\n"
        "  Remove-Item -Force $zip -ErrorAction SilentlyContinue\n"
        f"  $exePath = Join-Path $appDir '{exe_ps}'\n"
        "  if (Test-Path $exePath) { Start-Process -FilePath $exePath -WorkingDirectory $appDir }\n"
        "  'OK' | Out-File -FilePath $logFile -Encoding utf8\n"
        "} catch {\n"
        "  $_.Exception.Message | Out-File -FilePath $logFile -Encoding utf8\n"
        "  exit 1\n"
        "}\n"
    )


def launch_portable_updater(zip_path: Path, app_dir: Path | None = None) -> bool:
    """Escribe el script PowerShell auxiliar y lo lanza desacoplado en segundo plano."""
    target_dir = app_dir or get_app_dir()
    exe_name = Path(sys.executable).name if getattr(sys, "frozen", False) else "PC-Assistant.exe"
    script_text = build_portable_updater_script(
        zip_path=zip_path,
        app_dir=target_dir,
        exe_name=exe_name,
        pid=os.getpid(),
    )
    script_path = Path(tempfile.gettempdir()) / f"pc_assistant_apply_update_{os.getpid()}.ps1"
    script_path.write_text(script_text, encoding="utf-8")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
        creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
        close_fds=True,
    )
    return True


def run_git_pull_update(repo_dir: Path | None = None) -> tuple[bool, str]:
    """Actualiza el repositorio local mediante git pull --ff-only para modo código/dev."""
    target = repo_dir or get_app_dir()
    try:
        proc = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=CREATE_NO_WINDOW,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        return (proc.returncode == 0, out or "Repositorio actualizado.")
    except Exception as exc:
        return (False, str(exc))


def launch_dev_restarter(cwd: Path | None = None, pid: int = 0) -> bool:
    """Relanza pc-assistant en modo desarrollo tras esperar al cierre del PID actual."""
    work_dir = str(cwd or get_app_dir()).replace("'", "''")
    exe_ps = sys.executable.replace("'", "''")
    target_pid = int(pid or os.getpid())
    ps_script = (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        f"$targetPid = {target_pid}\n"
        "for ($i = 0; $i -lt 24; $i++) {\n"
        "  if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) { break }\n"
        "  Start-Sleep -Milliseconds 250\n"
        "}\n"
        "if (Get-Process -Id $targetPid -ErrorAction SilentlyContinue) {\n"
        "  Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue\n"
        "  Start-Sleep -Milliseconds 300\n"
        "}\n"
        f"Start-Process -FilePath '{exe_ps}' -ArgumentList '-m','pc_assistant.cli','ui' -WorkingDirectory '{work_dir}'\n"
    )
    script_path = Path(tempfile.gettempdir()) / f"pc_assistant_dev_restart_{target_pid}.ps1"
    script_path.write_text(ps_script, encoding="utf-8")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
        creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
        close_fds=True,
    )
    return True
