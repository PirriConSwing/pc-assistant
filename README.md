<div align="center">

# PC Assistant

**AI-powered Windows Desktop Optimizer, Network Manager & System Assistant**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](#)
[![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-ffb36b.svg)](LICENSE)

[🇬🇧 English](#english) · [🇪🇸 Español](#español) · [🌐 Català](#català)

</div>

---

<a name="english"></a>

## 🇬🇧 English

**PC Assistant** is a lightweight, privacy-first Windows desktop application (System Tray + GUI + CLI) that monitors hardware health, cleans safe temporary clutter, manages Windows startup apps, diagnoses your local network & router, and integrates **8 AI providers** with safe tool-calling.

### ✨ Key Features
- **System Dashboard**: Real-time radial gauges (**CPU, RAM, GPU, Primary Disk**), top memory-consuming processes, safe whitelisted temp cleanup (`>24h`), and live hardware/tracking specs (`My PC`).
- **Reversible Windows Startup Manager**: Enable/disable startup apps one by one via native `StartupApproved\Run` (100% reversible and synced with Task Manager).
- **Network & Gaming Manager**:
  - Dynamic network adapter detection (works on any PC's Ethernet or Wi-Fi).
  - Compact **live network sparkline** (real-time bandwidth graph with zero idle cost), 2-hop ping bottleneck diagnosis (LAN Router vs ISP), on-demand Cloudflare speedtest, and Wi-Fi channel congestion scanner.
  - LAN device discovery with editable aliases + encrypted router credentials in **Windows Credential Manager** (`keyring`).
  - Reversible DNS benchmark/changer and Gaming NIC power-saving optimizer with UAC elevation & rollback backup.
- **Windows Integrity & Disk Space**:
  - System file repair (**DISM, SFC, CHKDSK**) with reinforced confirmation warnings, punctual UAC elevation, and clean output.
  - **Disk Space Analyzer**: Static folder tree with clickable breadcrumbs, lazy subfolder expansion, in-place Recycle Bin cleanup, strict anti-deletion lock on critical Windows/AppData/thermal paths, optional **Full scan (Admin)**, built-in *"Why is this so large?"* explanations + **`What is this? (AI)`** button, and a **Drive Health & Detailed SMART (Admin)** bar (SSD wear life, temperature, power-on hours, and read/write errors).
- **Services & Tweaks**: Centralized control of telemetry/bloat services, privacy & performance tweaks, scheduled tasks, and Windows power plans — includes a **1-click safe profile** and reversible backup while always protecting critical Windows services and thermal/undervolt tools.
- **Optimization Presets (`Ctrl+6`)**: 4 ready-made profiles (*Balanced / Daily*, *Competitive Gaming*, *Privacy & Quiet*, *Max Performance / Light PC*), **1-click capture of your PC's current active state**, AI-guided + local Python preset wizard, full custom profile CRUD (`data/presets.json`), and reversible backup.
- **Collapsible Hybrid Multi-AI Chat**: Slide-out lateral chat drawer (`Ctrl+L`) with full **Markdown** rendering (headings, code blocks, tables), quick-action chips, live model selector, and 1-click **AI Plan** setup dialog.
- **1-Click In-App Auto-Updater**: Checks GitHub Releases and updates the portable app in 1 click while cleanly closing the `.exe`, replacing binaries without nesting, and preserving `.env` (API keys) and `data/` (backups, presets & aliases).
- **Accessibility & Personalization**: **100% localized ES / EN / CA** interface (tabs, tables, and modal dialogs), **6 eye-friendly themes** (5 dark — including *Granate Oscuro* — + 1 soft daylight), pill-bordered tabs, neutral clear buttons with hover status hints, custom vector logo & taskbar icon, `A+`/`A-` font scaling, keyboard shortcuts (`Ctrl+1..6`, `F5`, `Ctrl+L`), and **Environment Check** wizard on first launch.

### 🤖 Supported AI Providers

| Provider | Free Tier / Local | Tool Calling | Notes |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Yes ([Get free key](https://aistudio.google.com/apikey)) | Full native AFC | Default recommended provider |
| **Groq** (`llama-3.3-70b-versatile`) | Yes | Context-injected | Ultra-fast OpenAI-compatible API |
| **OpenRouter** (`:free` models) | Yes | Context-injected | Access multiple models with 1 key |
| **Ollama** (`llama3.2`, `qwen2.5:7b`) | 100% Local | Context-injected | Private, offline, no API key required |
| **OpenAI** (`gpt-4o-mini`, `gpt-4o`) | Paid | Context-injected | Standard OpenAI API |
| **Anthropic Claude** (`claude-3-5-haiku-latest`) | Paid | Context-injected | Up to 4096 output tokens |
| **DeepSeek** (`deepseek-chat`) | Paid | Context-injected | Low-cost OpenAI-compatible API |
| **Custom** (LM Studio, vLLM, etc.) | Local / Custom | Context-injected | Any OpenAI-compatible `Base URL` |

### 🛡️ Security & Privacy by Design
- **Policy Engine**: Only whitelisted temp cleanup runs automatically; anything with system/file/network impact requires a `dry-run` preview and explicit user confirmation.
- **Undervolt & Critical Process Protection**: Automatically blocks termination of critical Windows processes and thermal/undervolt tools (`ThrottleStop`, `XTU`, `MSI Afterburner`, `FanControl`).
- **Zero Plaintext Router Secrets**: Router passwords are stored exclusively in **Windows Credential Manager** (`keyring`).
- **Read-Only Folder Safe**: Automatically falls back to `%APPDATA%\PC-Assistant` if installed in a protected folder.

### 🚀 Quick Start

#### Option A — Portable Executable (No Python required)
1. Go to [**Releases**](../../releases) and download `PC-Assistant-v0.12.3-Portable.zip` (or latest).
   > **Note for previous versions (`< v0.12.3`):** Earlier releases are deprecated for 1-click self-updating. Download `v0.12.3` manually once (keeping your `.env` and `data/` folder) and 1-click updates will work automatically from `v0.12.3` onwards.
2. Unzip anywhere and double-click `PC-Assistant.exe`.
3. On first launch, use **Environment Check** or click **`⚡ Enable AI Plan`** in the top-right corner to paste a free key from [Google AI Studio](https://aistudio.google.com/apikey) (or Groq/OpenRouter, or pick local Ollama).

#### Option B — Run from Source (Developers)
```powershell
git clone https://github.com/PirriConSwing/pc-assistant.git
cd pc-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[ai,ui,dev]"
pc-assistant-ui
```

Run tests:
```powershell
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v
```

---

## 📄 License & Attribution
- **Copyright © 2026 PirriDev - Pau C. Fàbregas** — Licensed under the [MIT License](LICENSE).
- Third-party open-source notices are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<a name="español"></a>

## 🇪🇸 Español

**PC Assistant** es una aplicación de escritorio para Windows (Bandeja del sistema + Interfaz gráfica + CLI) diseñada para mantener tu ordenador optimizado, gestionar el arranque, diagnosticar tu red y router, y ofrecer un chat inteligente con **8 proveedores de IA** bajo un estricto motor de seguridad.

### ✨ Funciones Principales
- **Panel del Sistema**: Diales radiales en vivo (**CPU, RAM, GPU, Disco Principal**), procesos que más consumen, limpieza segura de temporales (`>24h`) y ventana **`ℹ Mi PC`** con todas las especificaciones y elementos rastreados.
- **Gestor de Inicio de Windows**: Activa o desactiva programas al arrancar uno por uno mediante `StartupApproved\Run` (100% reversible y sincronizado con el Administrador de tareas).
- **Gestor de Red y Gaming**:
  - Detección automática de los adaptadores de red de cualquier PC (Ethernet o Wi-Fi).
  - **Gráfica compacta de red en tiempo real** (sin consumo en reposo), diagnóstico de cuello de botella en 2 saltos (Router LAN vs Operador), test de velocidad bajo demanda (Cloudflare) y escáner de congestión de canales Wi-Fi.
  - Descubrimiento de dispositivos en tu red local con alias editables y credenciales del router cifradas en **Windows Credential Manager** (`keyring`).
  - Comparativa/cambio de DNS y optimización de ahorro de energía en tarjeta de red con elevación UAC puntual y copia de seguridad reversible.
- **Integridad de Windows y Espacio en Disco**:
  - Diagnóstico y reparación de archivos corruptos del sistema (**DISM, SFC, CHKDSK**) con avisos de confirmación reforzados, elevación UAC puntual y salida limpia.
  - **Espacio en Disco**: Árbol estático de carpetas con breadcrumbs clicables, carga perezosa de subcarpetas, envío reversible a la Papelera sin reseteos, seguro estricto anti-borrado de rutas críticas de Windows/AppData/undervolt, **Escaneo completo (Admin)** opcional, explicaciones *"Por qué ocupa tanto"* + botón **`¿Qué es esto? (IA)`**, y barra de **Salud del Disco + SMART detallado (Admin)** (vida útil SSD, temperatura, horas de uso y errores).
- **Servicios y Ajustes**: Control centralizado de servicios de telemetría/bloatware, ajustes de privacidad y rendimiento, tareas programadas y planes de energía de Windows — incluye **perfil seguro en 1 clic** y copia de seguridad reversible protegiendo siempre servicios críticos y herramientas de undervolt/térmicas.
- **Presets de Optimización (`Ctrl+6`)**: 4 perfiles listos para usar (*Equilibrado / Diario*, *Gaming Competitivo*, *Privacidad y Silencio*, *Rendimiento Máximo / PC Modesto*), **captura en 1 clic de tu estado actual** (`Guardar estado actual`), asistente IA + motor local en Python, gestión completa de perfiles propios (`data/presets.json`) y backup reversible.
- **Chat Desplegable Híbrido Multi-IA**: Panel lateral desplegable (`Ctrl+L`) con renderizado completo de **Markdown** (títulos, bloques de código y tablas), accesos rápidos, selector de modelo en vivo y diálogo **Configurar IA / Plan** en 1 clic.
- **Actualizador Integrado en 1 Clic**: Comprueba GitHub Releases y actualiza la app portátil en 1 clic cerrando limpiamente el `.exe`, reemplazando binarios sin anidar carpetas y preservando `.env` (claves API) y `data/` (backups, presets y alias).
- **Accesibilidad y Personalización**: Interfaz **100% traducida en ES / EN / CA** (pestañas, tablas y ventanas modales), **6 temas visuales suaves** (5 oscuros — incluyendo *Granate Oscuro* — + 1 claro de día), pestañas borde/pill y botones neutros con micro-hints al pasar el ratón, logo vectorial propio e icono en barra de tareas, escala de letra `A+`/`A-`, atajos de teclado (`Ctrl+1..6`, `F5`, `Ctrl+L`) y asistente **Estado del Entorno** al primer arranque.

### 🤖 Proveedores de IA Soportados

| Proveedor | Nivel Gratuito / Local | Tool Calling | Notas |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Sí ([Clave gratis](https://aistudio.google.com/apikey)) | Nativo (AFC) | Proveedor recomendado por defecto |
| **Groq** (`llama-3.3-70b-versatile`) | Sí | Contexto inyectado | API compatible con OpenAI ultra rápida |
| **OpenRouter** (modelos `:free`) | Sí | Contexto inyectado | Múltiples modelos con una sola clave |
| **Ollama** (`llama3.2`, `qwen2.5:7b`) | 100% Local | Contexto inyectado | Privado, sin Internet ni API Key |
| **OpenAI** (`gpt-4o-mini`, `gpt-4o`) | De pago | Contexto inyectado | API estándar de OpenAI |
| **Anthropic Claude** (`claude-3-5-haiku-latest`) | De pago | Contexto inyectado | Hasta 4096 tokens de salida |
| **DeepSeek** (`deepseek-chat`) | De pago | Contexto inyectado | API económica compatible con OpenAI |
| **Custom** (LM Studio, vLLM, etc.) | Local / Custom | Contexto inyectado | Cualquier `Base URL` compatible |

### 🛡️ Seguridad y Privacidad
- **Motor de Políticas (`PolicyEngine`)**: Solo la limpieza de temporales en lista blanca es automática; cualquier cambio con impacto muestra vista previa (`dry-run`) y exige confirmación explícita.
- **Protección de Undervolt y Procesos Críticos**: Impide cerrar procesos esenciales de Windows o utilidades térmicas (`ThrottleStop`, `XTU`, `MSI Afterburner`, `FanControl`).
- **Sin contraseñas en texto plano**: Las credenciales del router se guardan cifradas en **Windows Credential Manager**.
- **Sin errores de permisos**: Si se ejecuta desde una carpeta de solo lectura, guarda configuración y datos automáticamente en `%APPDATA%\PC-Assistant`.

### 🚀 Inicio Rápido

#### Opción A — Ejecutable Portable (Sin instalar Python)
1. Ve a [**Releases**](../../releases) y descarga `PC-Assistant-v0.12.3-Portable.zip` (o la última versión).
   > **Aviso para versiones anteriores (`< v0.12.3`):** Las versiones previas quedan obsoletas para el actualizador automático. Descarga `v0.12.3` manualmente esta única vez (conservando tu `.env` y carpeta `data/`) y a partir de `v0.12.3` las actualizaciones en 1 clic funcionarán automáticamente.
2. Descomprime en cualquier carpeta y abre `PC-Assistant.exe`.
3. Al arrancar por primera vez, usa **Estado del Entorno** o pulsa **`⚡ Activar Plan IA`** arriba a la derecha para pegar una clave gratuita de [Google AI Studio](https://aistudio.google.com/apikey) (o Groq/OpenRouter, o elegir Ollama local).

#### Opción B — Desde código fuente (Desarrolladores)
```powershell
git clone https://github.com/PirriConSwing/pc-assistant.git
cd pc-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[ai,ui,dev]"
pc-assistant-ui
```

Ejecutar pruebas:
```powershell
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v
```

---

<a name="català"></a>

## 🌐 Català

**PC Assistant** és una aplicació d'escriptori per a Windows (Safata del sistema + Interfície gràfica + CLI) dissenyada per mantenir el teu ordinador optimitzat, gestionar l'arrencada, diagnosticar la teva xarxa i el router, i oferir un xat intel·ligent amb **8 proveïdors d'IA** sota un estricte motor de seguretat.

### ✨ Funcions Principals
- **Tauler del Sistema**: Dials radials en temps real (**CPU, RAM, GPU, Disc Principal**), processos que més consumeixen, neteja segura de temporals (`>24h`) i finestra **`ℹ El meu PC`** amb totes les especificacions i elements rastrejats.
- **Gestor d'Inici de Windows**: Activa o desactiva programes a l'arrencada un per un mitjançant `StartupApproved\Run` (100% reversible i sincronitzat amb l'Administrador de tasques).
- **Gestor de Xarxa i Gaming**:
  - Detecció automàtica dels adaptadors de xarxa de qualsevol PC (Ethernet o Wi-Fi).
  - **Gràfica compacta de xarxa en temps real** (sense consum en repòs), diagnòstic de coll d'ampolla en 2 salts (Router LAN vs Operador), test de velocitat sota demanda (Cloudflare) i escàner de congestió de canals Wi-Fi.
  - Descobriment de dispositius a la xarxa local amb àlies editables i credencials del router xifrades a **Windows Credential Manager** (`keyring`).
  - Comparativa/canvi de DNS i optimització d'estalvi d'energia en targeta de xarxa amb elevació UAC puntual i còpia de seguretat reversible.
- **Integritat de Windows i Espai en Disc**:
  - Diagnòstic i reparació d'arxius corruptes del sistema (**DISM, SFC, CHKDSK**) amb avisos de confirmació reforçats, elevació UAC puntual i sortida neta.
  - **Espai en Disc**: Arbre estàtic de carpetes amb breadcrumbs clicables, càrrega mandrosa de subcarpetes, enviament reversible a la Paperera sense reinicis, segur estricte anti-esborrat de rutes crítiques de Windows/AppData/undervolt, **Escaneig complet (Admin)** opcional, explicacions *"Per què ocupa tant"* + botó **`Què és això? (IA)`**, i barra de **Salut del Disc + SMART detallat (Admin)** (vida útil SSD, temperatura, hores d'ús i errors).
- **Serveis i Ajustos**: Control centralitzat de serveis de telemetria/bloatware, ajustos de privadesa i rendiment, tasques programades i plans d'energia de Windows — inclou **perfil segur en 1 clic** i còpia de seguretat reversible protegint sempre serveis crítics i eines d'undervolt/tèrmiques.
- **Presets d'Optimització (`Ctrl+6`)**: 4 perfils llestos per usar (*Equilibrat / Diari*, *Gaming Competitiu*, *Privacitat i Silenci*, *Rendiment Màxim / PC Modest*), **captura en 1 clic de l'estat actual** (`Desar estat actual`), assistent IA + motor local en Python, gestió completa de perfils propis (`data/presets.json`) i còpia reversible.
- **Xat Desplegable Híbrid Multi-IA**: Tauler lateral desplegable (`Ctrl+L`) amb renderitzat complet de **Markdown** (títols, blocs de codi i taules), accessos ràpids, selector de model en directe i diàleg **Configurar IA / Pla** en 1 clic.
- **Actualitzador Integrat en 1 Clic**: Comprova GitHub Releases i actualitza l'app portàtil en 1 clic tancant netament l'`.exe`, substituint binaris sense niar carpetes i preservant `.env` (claus API) i `data/` (còpies, presets i àlies).
- **Accessibilitat i Personalització**: Interfície **100% traduïda en ES / EN / CA** (pestanyes, taules i finestres modals), **6 temes visuals suaus** (5 foscos — incloent-hi *Granate Oscuro* — + 1 clar de dia), pestanyes vora/pill i botons neutres amb micro-hints en passar el ratolí, logotip vectorial propi i icona a la barra de tasques, escala de lletra `A+`/`A-`, dreceres de teclat (`Ctrl+1..6`, `F5`, `Ctrl+L`) i assistent **Estat de l'Entorn** a la primera obertura.

### 🤖 Proveïdors d'IA Suportats

| Proveïdor | Nivell Gratuït / Local | Tool Calling | Notes |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Sí ([Clau gratis](https://aistudio.google.com/apikey)) | Natiu (AFC) | Proveïdor recomanat per defecte |
| **Groq** (`llama-3.3-70b-versatile`) | Sí | Context injectat | API compatible amb OpenAI ultra ràpida |
| **OpenRouter** (models `:free`) | Sí | Context injectat | Múltiples models amb una sola clau |
| **Ollama** (`llama3.2`, `qwen2.5:7b`) | 100% Local | Context injectat | Privat, sense Internet ni API Key |
| **OpenAI** (`gpt-4o-mini`, `gpt-4o`) | De pagament | Context injectat | API estàndard d'OpenAI |
| **Anthropic Claude** (`claude-3-5-haiku-latest`) | De pagament | Context injectat | Fins a 4096 tokens de sortida |
| **DeepSeek** (`deepseek-chat`) | De pagament | Context injectat | API econòmica compatible amb OpenAI |
| **Custom** (LM Studio, vLLM, etc.) | Local / Custom | Context injectat | Qualsevol `Base URL` compatible |

### 🛡️ Seguretat i Privacitat
- **Motor de Polítiques (`PolicyEngine`)**: Només la neteja de temporals en llista blanca és automàtica; qualsevol canvi amb impacte mostra vista prèvia (`dry-run`) i exigeix confirmació explícita.
- **Protecció d'Undervolt i Processos Crítics**: Impedeix tancar processos essencials de Windows o utilitats tèrmiques (`ThrottleStop`, `XTU`, `MSI Afterburner`, `FanControl`).
- **Sense contrasenyes en text pla**: Les credencials del router es desen xifrades a **Windows Credential Manager**.
- **Sense errors de permisos**: Si s'executa des d'una carpeta de només lectura, desa la configuració i les dades automàticament a `%APPDATA%\PC-Assistant`.

### 🚀 Inici Ràpid

#### Opció A — Executable Portable (Sense instal·lar Python)
1. Ves a [**Releases**](../../releases) i descarrega `PC-Assistant-v0.12.3-Portable.zip` (o l'última versió).
   > **Avís per a versions anteriors (`< v0.12.3`):** Les versions prèvies queden obsoletes per a l'actualitzador automàtic. Descarrega `v0.12.3` manualment aquesta única vegada (conservant el teu `.env` i carpeta `data/`) i a partir de `v0.12.3` les actualitzacions en 1 clic funcionaran automàticament.
2. Descomprimeix en qualsevol carpeta i obre `PC-Assistant.exe`.
3. A la primera obertura, fes servir **Estat de l'Entorn** o prem **`⚡ Activar Pla IA`** a dalt a la dreta per enganxar una clau gratuïta de [Google AI Studio](https://aistudio.google.com/apikey) (o Groq/OpenRouter, o triar Ollama local).

#### Opció B — Des de codi font (Desenvolupadors)
```powershell
git clone https://github.com/PirriConSwing/pc-assistant.git
cd pc-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[ai,ui,dev]"
pc-assistant-ui
```

Executar proves:
```powershell
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v
```

---

## 📄 License & Attribution
- **Copyright © 2026 PirriDev - Pau C. Fàbregas** — Licensed under the [MIT License](LICENSE).
- Third-party open-source notices are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
