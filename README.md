<div align="center">

# PC Assistant

**AI-powered Windows Desktop Optimizer, Network Manager & System Assistant**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](#)
[![PySide6](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-ffb36b.svg)](LICENSE)

[🇬🇧 English](#english) · [🇪🇸 Español](#español)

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
- **Accessibility & Personalization**: Auto-detected **EN / ES** interface, **5 eye-friendly themes** (4 dark + 1 soft daylight), `A+`/`A-` font scaling, keyboard shortcuts (`Ctrl+1..4`, `F5`, `Ctrl+L`), and **Environment Check** wizard on first launch.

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
- **Accesibilidad y Personalización**: Idioma automático **ES / EN**, **5 temas visuales suaves** (4 oscuros + 1 claro de día), escala de letra `A+`/`A-`, atajos de teclado (`Ctrl+1..4`, `F5`, `Ctrl+L`) y asistente **Estado del Entorno** al primer arranque.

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

## 📄 License & Attribution
- **Copyright © 2026 PirriDev - Pau C. Fàbregas** — Licensed under the [MIT License](LICENSE).
- Third-party open-source notices are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
