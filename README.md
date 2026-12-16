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
- **System Dashboard**: Real-time radial gauges (CPU, RAM, Primary Disk), top memory-consuming processes, safe whitelisted temp cleanup (`>24h`), and live hardware/tracking specs (`My PC`).
- **Reversible Windows Startup Manager**: Enable/disable startup apps one by one via native `StartupApproved\Run` (100% reversible and synced with Task Manager).
- **Network & Gaming Manager**:
  - Dynamic network adapter detection (works on any PC's Ethernet or Wi-Fi).
  - Live throughput, 2-hop ping bottleneck diagnosis (LAN Router vs ISP), on-demand Cloudflare speedtest, and Wi-Fi channel congestion scanner.
  - LAN device discovery with editable aliases + encrypted router credentials in **Windows Credential Manager** (`keyring`).
  - Reversible DNS benchmark/changer and Gaming NIC power-saving optimizer with UAC elevation & rollback backup.
- **Hybrid Multi-AI Chat**: Full **Markdown** rendering (headings, code blocks, tables), quick-action chips, live model selector, and 1-click **AI Plan** setup dialog.
- **Accessibility & Personalization**: Auto-detected **EN / ES / CA** interface, **5 eye-friendly themes** (4 dark + 1 soft daylight), `A+`/`A-` font scaling, keyboard shortcuts (`Ctrl+1..4`, `F5`, `Ctrl+L`), and **Environment Check** wizard on first launch.

### 🤖 Supported AI Providers

| Provider | Free Tier / Local | Tool Calling | Notes |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Yes (AI Studio) | Full native AFC | Default recommended provider |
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
1. Go to [**Releases**](../../releases) and download `PC-Assistant-v*-Portable.zip`.
2. Unzip anywhere and double-click `PC-Assistant.exe`.
3. On first launch, use **Environment Check** or click **`⚡ Enable AI Plan`** in the top-right corner to paste a free Gemini/Groq/OpenRouter key (or pick local Ollama).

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
- **Panel del Sistema**: Diales radiales en vivo (CPU, RAM, Disco Principal), procesos que más consumen, limpieza segura de temporales (`>24h`) y ventana **`ℹ Mi PC`** con todas las especificaciones y elementos rastreados.
- **Gestor de Inicio de Windows**: Activa o desactiva programas al arrancar uno por uno mediante `StartupApproved\Run` (100% reversible y sincronizado con el Administrador de tareas).
- **Gestor de Red y Gaming**:
  - Detección automática de los adaptadores de red de cualquier PC (Ethernet o Wi-Fi).
  - Velocidad en vivo, diagnóstico de cuello de botella en 2 saltos (Router LAN vs Operador), test de velocidad bajo demanda (Cloudflare) y escáner de congestión de canales Wi-Fi.
  - Descubrimiento de dispositivos en tu red local con alias editables y credenciales del router cifradas en **Windows Credential Manager** (`keyring`).
  - Comparativa/cambio de DNS y optimización de ahorro de energía en tarjeta de red con elevación UAC puntual y copia de seguridad reversible.
- **Chat Híbrido Multi-IA**: Renderizado completo de **Markdown** (títulos, bloques de código y tablas), accesos rápidos, selector de modelo en vivo y diálogo **Configurar IA / Plan** en 1 clic.
- **Accesibilidad y Personalización**: Idioma automático **ES / EN / CA**, **5 temas visuales suaves** (4 oscuros + 1 claro de día), escala de letra `A+`/`A-`, atajos de teclado (`Ctrl+1..4`, `F5`, `Ctrl+L`) y asistente **Estado del Entorno** al primer arranque.

### 🤖 Proveedores de IA Soportados

| Proveedor | Nivel Gratuito / Local | Tool Calling | Notas |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Sí (AI Studio) | Nativo (AFC) | Proveedor recomendado por defecto |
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
1. Ve a [**Releases**](../../releases) y descarga `PC-Assistant-v*-Portable.zip`.
2. Descomprime en cualquier carpeta y abre `PC-Assistant.exe`.
3. Al arrancar por primera vez, usa **Estado del Entorno** o pulsa **`⚡ Activar Plan IA`** arriba a la derecha para pegar una clave gratuita de Gemini/Groq/OpenRouter (o elegir Ollama local).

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
- **Tauler del Sistema**: Dials radials en temps real (CPU, RAM, Disc Principal), processos que més consumeixen, neteja segura de temporals (`>24h`) i finestra **`ℹ El meu PC`** amb totes les especificacions i elements rastrejats.
- **Gestor d'Inici de Windows**: Activa o desactiva programes a l'arrencada un per un mitjançant `StartupApproved\Run` (100% reversible i sincronitzat amb l'Administrador de tasques).
- **Gestor de Xarxa i Gaming**:
  - Detecció automàtica dels adaptadors de xarxa de qualsevol PC (Ethernet o Wi-Fi).
  - Velocitat en directe, diagnòstic de coll d'ampolla en 2 salts (Router LAN vs Operador), test de velocitat sota demanda (Cloudflare) i escàner de congestió de canals Wi-Fi.
  - Descobriment de dispositius a la xarxa local amb àlies editables i credencials del router xifrades a **Windows Credential Manager** (`keyring`).
  - Comparativa/canvi de DNS i optimització d'estalvi d'energia en targeta de xarxa amb elevació UAC puntual i còpia de seguretat reversible.
- **Xat Híbrid Multi-IA**: Renderitzat complet de **Markdown** (títols, blocs de codi i taules), accessos ràpids, selector de model en directe i diàleg **Configurar IA / Pla** en 1 clic.
- **Accessibilitat i Personalització**: Idioma automàtic **ES / EN / CA**, **5 temes visuals suaus** (4 foscos + 1 clar de dia), escala de lletra `A+`/`A-`, dreceres de teclat (`Ctrl+1..4`, `F5`, `Ctrl+L`) i assistent **Estat de l'Entorn** a la primera obertura.

### 🤖 Proveïdors d'IA Suportats

| Proveïdor | Nivell Gratuït / Local | Tool Calling | Notes |
| :--- | :---: | :---: | :--- |
| **Google Gemini** (`gemini-3.5-flash-lite`) | Sí (AI Studio) | Natiu (AFC) | Proveïdor recomanat per defecte |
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
1. Ves a [**Releases**](../../releases) i descarrega `PC-Assistant-v*-Portable.zip`.
2. Descomprimeix en qualsevol carpeta i obre `PC-Assistant.exe`.
3. A la primera obertura, fes servir **Estat de l'Entorn** o prem **`⚡ Activar Pla IA`** a dalt a la dreta per enganxar una clau gratuïta de Gemini/Groq/OpenRouter (o triar Ollama local).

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
