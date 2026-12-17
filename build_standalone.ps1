# Script reproducible para generar la versión standalone portable de PC Assistant
param(
    [string]$Version = "0.8.0"
)
$ErrorActionPreference = "Stop"

$cleanVersion = $Version.TrimStart("v")
$proj = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $proj

$pyinstaller = Join-Path $proj ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyinstaller)) { $pyinstaller = "pyinstaller" }
$icon = Join-Path $proj "assets\pc-assistant.ico"
$distDir = Join-Path $proj "dist\PC-Assistant"
$zipPath = Join-Path $proj "dist\PC-Assistant-v$cleanVersion-Portable.zip"

$oldZips = @(
    (Join-Path $proj "dist\PC-Assistant-Portable.zip"),
    (Join-Path $proj "dist\PC-Assistant-v0.3b-Portable.zip"),
    $zipPath
)
if (Test-Path $distDir) { Remove-Item -Recurse -Force $distDir }
foreach ($old in $oldZips) {
    if (Test-Path $old) { Remove-Item -Force $old }
}

& $pyinstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name "PC-Assistant" `
    --icon "$icon" `
    --paths "src" `
    --hidden-import keyring.backends.Windows `
    --hidden-import win32ctypes.core `
    --hidden-import win32ctypes.core.ctypes `
    --hidden-import markdown `
    --hidden-import markdown.extensions.tables `
    --hidden-import markdown.extensions.fenced_code `
    --hidden-import markdown.extensions.nl2br `
    --hidden-import markdown.extensions.sane_lists `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebEngineQuick `
    --exclude-module PySide6.QtWebChannel `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.QtPdfWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQuickWidgets `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtMultimediaWidgets `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtDataVisualization `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtSvg `
    --exclude-module PySide6.QtTest `
    --exclude-module pytest `
    "src\pc_assistant\ui\app.py"

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Añadir archivos seguros de usuario (NUNCA .env real ni data/)
Copy-Item (Join-Path $proj ".env.example") (Join-Path $distDir ".env.example")
Copy-Item (Join-Path $proj "LICENSE") (Join-Path $distDir "LICENSE")
Copy-Item (Join-Path $proj "THIRD_PARTY_NOTICES.md") (Join-Path $distDir "THIRD_PARTY_NOTICES.md")

$readmeFriend = @"
# PC Assistant v$cleanVersion (Versión Portable para Windows)

No necesitas instalar Python ni dependencias.

## Cómo usarlo
1. Descomprime toda esta carpeta en cualquier sitio (por ejemplo, en tu Escritorio o en `C:\Apps\PC-Assistant`).
2. Haz doble clic en `PC-Assistant.exe`.
3. Al abrirlo por primera vez, verás la ventana **Estado del Entorno** que comprueba tu hardware, adaptadores de red y configuración de IA con una guía rápida de 30 segundos.
4. Al pulsar la **X** para cerrar, puedes elegir entre **Cerrar completamente** o **Minimizar a la bandeja**.

## Activar el Chat con IA (Gemini gratuito en 1 clic)
Sin clave API, la app ya funciona al 100% en modo local.

Para activar el chat inteligente (con formato Markdown, tablas y diagnóstico en vivo):
1. Consigue una clave gratuita en: https://aistudio.google.com/apikey
2. Dentro de PC Assistant, pulsa el botón pulsante **`⚡ Activar Plan IA`** en la esquina superior derecha (no hace falta editar `.env` a mano).
3. Elige proveedor (Gemini / OpenAI / Claude), tu plan, pega tu clave y pulsa **Guardar y activar**.

## Novedades incluidas en v$cleanVersion
- Detección automática del adaptador de red de tu ordenador (`↻ Detectar`).
- Chat con renderizado completo de Markdown, bloques de código y tablas.
- Escala de letra **`A+` / `A-`** en la cabecera y atajos de teclado (`Ctrl+1..4`, `F5`, `Ctrl+L`).
- Credenciales de router cifradas en **Windows Credential Manager**.
"@
Set-Content -Path (Join-Path $distDir "LEEME.txt") -Value $readmeFriend -Encoding UTF8

# Comprimir en ZIP listo para compartir
Compress-Archive -Path $distDir -DestinationPath $zipPath -CompressionLevel Optimal

$sizeMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 2)
Write-Host "BUILD_OK=$zipPath ($sizeMb MB)"
