# ULTRON v2.0.0 — Enterprise Multi-Agent AI Desktop Operating System

**Autonomous Multi-Agent Desktop & Mobile AI OS** featuring a **React 19 + TypeScript Enterprise Studio**, **Hybrid Python + Rust (`ultron_native`) Backend**, **Canonical Holographic 3D Viseme Avatar**, **Unlimited Custom Parallel Agents**, **FreeLLMAPI & Multi-Provider Encrypted Vault**, **Gemini Live Real-Time Voice**, **DAG Workflow Automation**, **RBAC Security**, **Observability & Audit Logs**, **Plugin Marketplace**, and **Wireless Android ADB Control**.

[![Latest Release](https://img.shields.io/github/v/release/Mahbub0001/ULTRON-Multi_Agent_Desktop_Assistant-?color=00d4ff&label=Download%20Release)](https://github.com/Mahbub0001/ULTRON-Multi_Agent_Desktop_Assistant-/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![React 19 + TS](https://img.shields.io/badge/UI-React%2019%20%2B%20TypeScript-00d4ff?logo=react&logoColor=white)](frontend/)
[![Hybrid Rust](https://img.shields.io/badge/backend-Python%20%2B%20Rust%20(PyO3)-ff6b00?logo=rust&logoColor=white)](native/ultron_native/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI%20%2B%20WebSocket-009688?logo=fastapi&logoColor=white)](dashboard/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-lightgrey.svg)](#-desktop-installation-windows)

---

## Download & Install (Windows Desktop)

Grab the latest standalone desktop installer from **[GitHub Releases](https://github.com/Mahbub0001/ULTRON-Multi_Agent_Desktop_Assistant-/releases/latest)**:

| Package | Best For | Size |
|---|---|---|
| **`ultron_nibir.exe`** (Inno Setup Installer) | Recommended 1-click Windows setup wizard with Desktop/Start Menu shortcuts & uninstaller | ~270 MB |
| **`ULTRON-v2.0.0-windows-x64.zip`** | Portable version — extract anywhere and run `Install-ULTRON.bat` or `ULTRON.exe` | ~400 MB |

> **Zero leaked secrets:** Release builds ship with sanitized configuration templates only. Enter your own API keys inside **Providers & Keys** after launch — they are encrypted locally via Fernet (`data/vault.enc`).

---

## Overview

**ULTRON** is an enterprise-grade personal AI operating system built for real-time voice interaction, desktop & browser automation, and **parallel multi-agent execution**.

Unlike single-prompt chatbots or static voice wrappers, ULTRON combines:
- A **React 19 + TypeScript Command Center** with customizable themes, density, panel toggles, and a `Ctrl+K` command palette.
- A **Hybrid Python + Rust backend** where CPU-bound audio echo suppression and 3D avatar projection/shading hot paths run in compiled Rust (`ultron_native`, PyO3) with automatic pure-Python fallback.
- An **unlimited Custom Agent Builder** that lets you create dedicated specialist agents with custom prompts, LLM providers (including **FreeLLMAPI**), tool allow-lists, directory sandboxes, and parallel worker queues.
- A **Multi-Provider LLM Router & Fernet-Encrypted Secret Vault** so you can switch between Gemini, FreeLLMAPI, OpenAI, OpenRouter, Groq, Anthropic Claude, Ollama, or any custom OpenAI-compatible server with automatic fallback.

---

## Key Features

| Module | What It Delivers |
|---|---|
| **React Enterprise Studio UI** | Responsive desktop app window (`ui.py` bridge) with 4 themes (Obsidian, Midnight, Slate, Light), custom accent colors, compact/comfortable density, font scaling, configurable panels, and `Ctrl+K` command palette |
| **Holographic 3D Viseme Avatar** | Canonical MediaPipe low-poly cyan wireframe head rendered from `core/face_model.obj` with glowing orange irises, blink/gaze saccades, live viseme lip-sync, `SPEAKING` status readout, and 33-bar waveform equalizer |
| **Unlimited Custom Agents & Parallel Engine** | Create, edit, duplicate, and delete agents (`config/agents.json`). Per-agent persona, provider/model override, tool RBAC allow-list, directory sandbox, private/shared memory, pause/resume/cancel/retry, parallel batch dispatch, concurrency limit (`1–16`), file locking, and Swarm Supervisor auto-splitting |
| **Multi-Provider Router & FreeLLMAPI** | Built-in support for **Google Gemini**, **FreeLLMAPI** (`:3001/v1` self-hosted & `:31415/v1` desktop app with `auto`, `auto:fast`, `auto:smart`, `auto:reliable`), **OpenAI**, **OpenRouter**, **Groq**, **Anthropic Claude**, **Ollama**, and custom OpenAI-compatible endpoints with fallback chain, 429 cooldowns, latency tests, and live model discovery |
| **Encrypted Secret Vault** | Fernet (`AES-128-CBC + HMAC-SHA256`) local storage in `data/vault.enc` with masked UI previews and 1-click master key rotation |
| **Workflows & Automation Templates** | Reusable parallel DAG workflows with `{{input}}` and `{{prev.<step_id>}}` interpolation. Ships with **Research → Write Doc → Review**, **Parallel Code + Ops Audit**, and **Design → Build → Document** |
| **Human-in-the-Loop Approval Center** | Thread-safe approval queue for irreversible actions (`core/confirm.py`) plus 1-click rollback via the **Universal Undo Stack** (`core/undo.py`) |
| **Observability & Audit Logs** | Append-only structured JSONL audit log (`data/audit/events.jsonl`) with KPI cards (events, error rate, avg latency, tokens), search/filters, and **JSON/CSV export** |
| **Security & RBAC Sandbox** | Global and per-agent allowed directories, blocked shell regex patterns, risky tool guards, and paired phone session revocation |
| **Plugins & Skills Marketplace UI** | Discover, enable/disable, configure (`PLUGIN_SETTINGS`), delete, and install AST-validated drop-in `.py` plugins without editing core code |
| **Real-Time Gemini Live Voice & Vision** | Bi-directional streaming audio conversation with natural interruptions, push-to-talk (`Ctrl+Space`), offline **"Hey Ultron"** wake word, screen/webcam vision, and acoustic self-echo guard |
| **Wireless Android Phone Control** | Wi-Fi ADB + optional native companion for flashlight, apps, volume, battery, screenshots, alarms, routines, Unicode typing, and notification direct replies |
| **Desktop, Browser & Document Automation** | Playwright browser automation, Windows UIA desktop verification, multi-drive file controller (`C:`, `D:`, `E:`), Word `.docx` executive report generator, Excel table read-back, and background music playback |

---

## Multi-Provider & FreeLLMAPI Support

Open **Providers & Keys** in the React Studio UI to configure any combination of providers:

| Provider | Default Endpoint | Key Required | Notes |
|---|---|---|---|
| **Google Gemini** | `https://generativelanguage.googleapis.com` | Yes | Primary voice & multimodal engine (Gemini Live + REST) |
| **FreeLLMAPI** | `http://localhost:3001/v1` or `http://127.0.0.1:31415/v1` | Yes (Unified key) | Quick presets for `auto`, `auto:fast`, `auto:smart`, `auto:reliable` |
| **OpenAI** | `https://api.openai.com/v1` | Yes | `gpt-4o-mini`, `gpt-4o`, `gpt-4.1-mini`, `gpt-4.1` |
| **OpenRouter** | `https://openrouter.ai/api/v1` | Yes | Free & paid multi-model routing |
| **Groq** | `https://api.groq.com/openai/v1` | Yes | Ultra-fast inference |
| **Anthropic Claude** | `https://api.anthropic.com/v1` | Yes | `claude-3-5-sonnet-latest`, `claude-3-5-haiku-latest` |
| **Ollama (Local)** | `http://localhost:11434` | No | Fully offline local LLM execution |
| **Custom OpenAI-Compatible** | Any URL (LM Studio, vLLM, Jan, LocalAI) | Optional | Add unlimited custom endpoints |

---

## Custom Agents & Parallel Workflows

Default resident roster (fully editable and expandable with unlimited custom agents):
- **Alice** — Senior Research Analyst (deep research, fact-checking, synthesis)
- **Bob** — Software Architect & Developer (code investigation, surgical edits, syntax checks, testing)
- **Carol** — System Ops & Automator (Windows operations, telemetry, file workflows)
- **Dave** — Creative & Communications Specialist (executive reports, documentation, changelogs)

**Swarm Supervisor Mode:** Describe a complex goal in the Command Center — ULTRON automatically splits it into independent subtasks and dispatches them in parallel across matching enabled agents.

**DAG Workflows:** Build reusable templates where steps with no pending dependencies execute simultaneously across the worker pool with per-file resource locks to prevent conflicts.

---

## Quick Start (Run From Source)

### Prerequisites
- **Python** 3.11–3.14 (64-bit)
- **Node.js** 18+ (only needed if modifying `frontend/`)
- **OS:** Windows 10/11 (primary), macOS/Linux (core features)
- **API Key:** Gemini key from [Google AI Studio](https://aistudio.google.com/app/apikey), or a **FreeLLMAPI** unified key, or local **Ollama**

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/Mahbub0001/ULTRON-Multi_Agent_Desktop_Assistant-.git
cd ULTRON-Multi_Agent_Desktop_Assistant-

python -m venv .venv
.venv\Scripts\python.exe setup.py
```

### 2. Build the React Enterprise Studio (optional if already built)
```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Configure API Keys
Copy `config/api_keys.example.json` to `config/api_keys.json` (or configure everything from the **Providers & Keys** UI after launch):
```json
{
  "gemini_api_key": "YOUR_GEMINI_API_KEY_HERE",
  "os_system": "windows",
  "user_name": "Your Name",
  "response_language": "Bengali",
  "android_device_ip": ""
}
```

### 4. Launch ULTRON
```bash
.venv\Scripts\python.exe main.py
```
On Windows, you can also run `run_jarvis.bat`.

### Optional: Build the Rust Native Accelerator (`ultron_native`)
```powershell
.\scripts\build_native.ps1
```
Requires Rust stable MSVC toolchain and Visual Studio C++ Build Tools. If not built, ULTRON automatically falls back to pure Python with zero errors.

---

## Testing & Verification

```bash
# Run full automated test suite (excluding scratch/)
.venv\Scripts\python.exe -m pytest tests/ -q

# Build & type-check the React frontend
cd frontend && npm run build && cd ..

# Validate a packaged desktop bundle without starting mic/audio
dist\ULTRON\ULTRON.exe --check-bundle scratch\bundle-report.json
```

---

## Project Architecture

```text
ULTRON/
├── main.py                      # Core event loop — Gemini Live session, audio I/O, visemes
├── ui.py                        # Lightweight desktop bridge launching the React Studio window
├── frontend/                    # React 19 + TypeScript + Vite + Tailwind CSS v4 Enterprise Studio
│   └── src/
│       ├── components/          # HoloAvatarCanvas (3D face), CommandPalette (Ctrl+K), AgentIcon
│       └── views/               # CommandCenter, Agents, Workflows, Providers, Approvals, Audit, Plugins, Security, Settings
├── dashboard/
│   ├── server.py                # FastAPI + Uvicorn server, TLS/QR pairing, remote phone audio
│   └── api_routes.py            # Enterprise REST API + live /ws/studio WebSocket hub
├── core/
│   ├── agent_town.py            # Dynamic custom agent CRUD, parallel pool, file locks, Swarm Supervisor
│   ├── provider_manager.py      # Multi-provider LLM router (Gemini, FreeLLMAPI, OpenAI, OpenRouter, Groq, Anthropic, Ollama)
│   ├── secret_vault.py          # Fernet-encrypted local API key vault + key rotation
│   ├── security.py              # RBAC tool allow-lists, directory sandbox, command denylist
│   ├── audit_log.py             # Structured JSONL observability log, KPIs, CSV/JSON export
│   ├── workflows.py             # Parallel DAG workflow template engine
│   ├── confirm.py               # Thread-safe human-in-the-loop approval queue
│   ├── avatar_mesh.py           # Canonical MediaPipe face mesh loader (face_model.obj)
│   ├── echo.py                  # Acoustic echo guard (Rust-accelerated when built)
│   └── plugin_loader.py         # Drop-in plugin discovery, validation & settings schemas
├── native/ultron_native/        # Optional Rust PyO3 accelerator (echo.rs, avatar.rs)
├── actions/                     # Modular OS, browser, Office, search, file & media tools
├── plugins/                     # Drop-in plugins (Android ADB, Calendar Sync, App Focus)
├── memory/                      # Long-term memory & configuration manager
├── tests/                       # 290+ unit & integration tests
├── ultron.spec                  # PyInstaller standalone desktop build spec
├── prepare_app_bundle.py        # Clean sanitized bundle builder (includes frontend/dist/)
└── installer.iss                # Inno Setup 6 Windows installer script (ultron_nibir.exe)
```

---

## Documentation

- [Android Phone Control & Companion Setup](docs/android-phone.md)
- [Browser Control Guide](docs/browser-control.md)
- [Windows Build Notes](docs/windows-build.md)
- [Hybrid Python + Rust Design Spec](docs/superpowers/specs/2026-12-25-ultron-native-rust-hybrid-design.md)

---

## License

Released under the [MIT License](LICENSE). Built by [Mahbub0001](https://github.com/Mahbub0001).
