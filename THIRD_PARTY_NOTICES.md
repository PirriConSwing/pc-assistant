# Third-Party Licenses & Notices

**PC Assistant** (`Copyright (c) 2026 PirriDev - Pau C. Fàbregas`, MIT License) builds upon the following open-source libraries:

| Package | License | Notes |
| :--- | :--- | :--- |
| **PySide6** (Qt for Python) | LGPL-3.0 | Dynamically linked in portable `--onedir` builds so Qt shared libraries can be replaced by the user in compliance with LGPL v3. |
| **psutil** | BSD-3-Clause | System and process monitoring. |
| **markdown** | BSD-3-Clause | Markdown rendering in chat bubbles. |
| **pydantic** & **pydantic-settings** | MIT | Configuration and validation. |
| **keyring** | MIT | Secure credential storage via Windows Credential Manager. |
| **google-genai** | Apache-2.0 | Official Google Gemini SDK. |
| **requests** | Apache-2.0 | HTTP client for OpenAI-compatible providers & speedtest. |
| **pytest** *(dev only)* | MIT | Automated test suite (excluded from portable builds). |
