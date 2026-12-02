# WhisperDnD & Study

[Leer en Español](README.es.md)

**WhisperDnD & Study** is a local-first web and desktop application for recording or importing long-form audio, transcribing speech locally or in the cloud, and generating grounded, structured documents through two strictly isolated workspaces: **Work & Study** (meetings, lectures, and productivity) and **D&D** (tabletop RPG sessions and campaign knowledge management).

> **Current Stage:** Pre-installer desktop beta running from source on Windows (`127.0.0.1` loopback by default). Desktop profile isolation, request-origin security guards, and offline test suites are implemented; a packaged standalone `.exe` installer has not yet been certified on third-party machines.

---

## Problem Statement

Long recordings from classes, technical meetings, or multi-hour tabletop sessions are tedious to review manually, and raw speech-to-text transcripts often contain speaker attribution noise, phonetic misspellings of proper nouns, or unverified LLM hallucinations when summarized directly.

WhisperDnD & Study provides a controlled pipeline from audio capture to verified documentation:
1. It records multi-channel audio (microphone + system/application audio) or imports media files, processing speech either locally via `faster-whisper` or remotely via Groq.
2. It enforces strict separation between professional/academic outputs (**Work & Study**) and cumulative multi-session entity tracking (**D&D**), pairing Gemini generation with transcript-grounding checks, human-in-the-loop review, Markdown/DOCX export, and optional Google Drive backup.

---

## Dual Workspaces & Verified Features

### 1. Work & Study Workspace (Meetings, Lectures & Productivity)
- **Two Validated Document Formats (`document_format`):**
  - **Study Notes (`academic`):** Structured lecture guides with conceptual explanations, technical terminology, KaTeX mathematical formula rendering, and self-review material grounded in the transcript.
  - **Meeting Summary (`executive`):** Concise meeting minutes extracting executive summary, decisions/agreements, action items, owners, and blockers—explicitly constrained against inventing unmentioned owners, deadlines, or commitments.
- **Searchable Document Library:** Dedicated history (`apuntes_historial.json`) filtered strictly from RPG files, with category filters (Study Guides, Meeting Summaries, Action Items, Glossary/Formulas) and one-click `.docx` / `.md` export.

### 2. D&D Workspace (Session Chronicles & Campaign Wiki)
- **Party Roster & Phonetic Normalization:** Manages Dungeon Master and player characters (species, class/subclass, active character marker) and normalizes phonetic transcript variants against known roster names (`roster_normalizer.py`).
- **Cumulative Campaign Wiki:** Tracks sessions, quests, NPCs, player characters, locations, and items across a campaign (`CampaignManager`), supporting both single-file JSON and modular directory storage.
- **Human-in-the-Loop Canon Review (`canon-review.html`):** Reviews and edits AI-proposed entity additions or updates before committing them to the persistent campaign state, preventing silent state corruption.

### 3. Audio Capture, Hybrid Transcription & Evaluation
- **Three Audio Ingestion Paths:**
  1. Live dual-channel recording on Windows (`soundcard` + `soundfile`) with microphone noise-gate filtering (`mic_volume_gate.py`) and segmented part-file persistence (`recording_files.py`).
  2. Local audio/video file upload with FFmpeg / `pydub` normalization and chunking.
  3. Media URL audio extraction via `yt-dlp`.
- **Local & Cloud Speech-to-Text:** Switch per run between local offline inference (`faster-whisper` on CPU/GPU) and cloud transcription (`Groq Whisper API`). *Note: choosing local transcription keeps audio local, while document generation still sends transcript text and context to Gemini.*
- **Transcription Evaluation Metrics:** Includes automated **WER (Word Error Rate)** and **CER (Character Error Rate)** calculation, text normalization, and key-redacted evaluation reports (`src/transcription/test_reporter.py`).

### 4. External Services, Persistence & Local Security
- **Optional Google Drive Sync:** Incremental backup and restore via Google OAuth 2.0 (`drive.file` scope) with single-use, time-bounded OAuth `state` validation and server-side token handling (`drive_client.py`).
- **Quota & Diagnostic Tracking:** Tracks local vs. cloud processing usage, estimates remaining safe audio duration when token quota is low (`quota_tracker.py`), and offers a downloadable, content-free error report (`WhisperDnD-reporte-errores.txt`) that excludes audio, transcripts, API keys, and OAuth tokens.
- **Loopback & Origin Hardening:** Binds to `127.0.0.1` by default and validates `Host` and browser `Origin` / `Sec-Fetch-Site` headers (`src/api/request_security.py`) to block cross-site browser requests.

---

## Screenshots

| Work & Study — Audio Capture & Format Selection | Work & Study — Document Library & KaTeX Study Guide |
| :---: | :---: |
| ![Work & Study Capture](docs/screenshots/01-work-study-capture.png) | ![Work & Study Library](docs/screenshots/02-work-study-library.png) |

| D&D Mode — Campaign Session & Party Roster | D&D Mode — Campaign Wiki & Session Chronicles |
| :---: | :---: |
| ![D&D Session & Roster](docs/screenshots/03-dnd-session-roster.png) | ![D&D Campaign Wiki](docs/screenshots/04-dnd-campaign-wiki.png) |

---

## Tech Stack

- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic
- **Speech-to-Text & Audio:** `faster-whisper`, `groq`, `soundcard`, `soundfile`, `pydub`, `numpy`, `yt-dlp`, FFmpeg / `ffprobe`
- **LLM & Document Export:** `google-genai` (Google Gemini API), `python-docx`, `json-repair`
- **Cloud Sync:** `google-api-python-client`, `google-auth-oauthlib` (Google Drive API v3)
- **Frontend:** Vanilla JavaScript ES modules (`static/js/`), HTML5, Tailwind CSS CLI (`3.4`), vendored local KaTeX, Marked, DOMPurify, and Inter font assets (offline-ready UI shell)
- **Testing:** `pytest` + Python `unittest` (network-blocked offline harness), Node.js native test runner (`node:test`)

---

## Architecture Overview

```text
WhisperDnD/
├── main.py                      # Standard localhost launcher (127.0.0.1:8080, rotating logs)
├── desktop.py                   # Isolated desktop profile entry (%LOCALAPPDATA% separation)
├── src/
│   ├── runtime_paths.py         # Deterministic path resolution (development vs. desktop profile)
│   ├── api/
│   │   ├── server.py            # FastAPI app, middleware wiring, health/shutdown & core pipelines
│   │   ├── request_security.py  # Host/Origin/Sec-Fetch-Site validation & no-store API headers
│   │   ├── support_report.py    # Sanitized, content-free error history exporter
│   │   └── routers/             # Modular endpoints: audio, transcription, academic, campaigns, drive
│   ├── transcription/           # faster-whisper local, Groq cloud, dual recorder, gate & WER/CER reporter
│   ├── summarizer/              # Gemini client, prompts, document_formats, grounding & diagnostics
│   ├── storage/                 # CampaignManager, canon review, Drive sync, recovery & quota tracker
│   └── exporters/               # Structured Markdown (.md) and Word (.docx) builders
├── static/                      # SPA frontend (index.html, canon-review.html, modular JS & vendored libs)
├── scripts/                     # Offline test runner, desktop smoke check & frontend build script
└── tests/                       # Backend pytest suite and frontend node:test suite (tests/frontend/)
```

---

## Installation & Local Execution

### Prerequisites
- **Python 3.11** (verified with Python 3.11.9 on Windows).
- **FFmpeg & `ffprobe`** available in `PATH` (required for media conversion, file imports, and audio chunking).
- **Node.js 18+** (optional for running the app; required only to execute frontend tests or rebuild Tailwind CSS).

### 1. Clone and set up the virtual environment

```powershell
git clone https://github.com/roymc2010-debug/WhisperDnD.git
cd WhisperDnD

py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure environment variables or UI API keys

Copy `.env.example` to `.env` (or configure keys directly inside the app's **Settings / Ajustes** panel, which stores provider keys in browser storage for your local origin):

```env
# Optional in .env if entered via the Settings UI
GEMINI_API_KEY=your_gemini_api_key_here
GROQ_API_KEY=your_groq_api_key_here

# Loopback binding by default; explicit configuration required for LAN/tunnels
WHISPER_HOST=127.0.0.1
WHISPER_TRUSTED_HOSTS=
WHISPER_ALLOWED_ORIGINS=

# Local faster-whisper defaults
WHISPER_MODEL_SIZE=base
WHISPER_DEVICE=auto
WHISPER_COMPUTE_TYPE=int8

# Default Gemini model
GEMINI_MODEL=gemini-2.5-flash
PORT=8080
```

| Service | Purpose | Required? |
| :--- | :--- | :--- |
| **Google Gemini** | Generates Study Notes, Meeting Summaries, and D&D Chronicles | Required for AI document generation ([Google AI Studio](https://aistudio.google.com/apikey)) |
| **Groq** | Cloud Whisper speech-to-text | Optional if using local `faster-whisper` ([Groq Console](https://console.groq.com/keys)) |
| **Google Drive** | Incremental cloud backup (`drive.file`) | Optional; uses OAuth 2.0 `credentials.json`, not a pasted API key |

### 3. Launch the application

- **Standard local run:**
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
  Opens at `http://localhost:8080` (or use `iniciar_whisper_dnd.bat` on Windows).
- **Isolated pre-EXE desktop profile check:**
  Run `comprobar_antes_del_exe.bat` (environment check) or `probar_antes_del_exe.bat` to launch `desktop.py` on `http://localhost:8082` using an isolated `%LOCALAPPDATA%\WhisperDnD-Pruebas` directory without touching development data or `.env`.

---

## Running Automated Tests

All automated test suites run offline using temporary directories and mocked external providers without making network calls or modifying user data:

1. **Backend Test Suite (offline socket-blocked harness):**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/run_offline_tests.py -q
   ```
2. **Frontend Unit & DOM Tests:**
   ```powershell
   node --test tests/frontend/*.test.cjs
   ```
3. **Real Server Process Smoke Verification:**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/verify_desktop_smoke.py
   ```
   *(Starts a real server process against an empty temporary profile, verifies HTML delivery, support report headers, cross-origin rejection, instance reuse, and clean shutdown.)*

---

## Documentation Index

- **Design & Workflows:** [Work & Study Format Spec](docs/design/WORK_STUDY.md) · [Desktop Design Notes](docs/design/DESIGN.md) · [D&D Guide](docs/design/GUIA_DND.md)
- **Architecture Decision Records (ADRs):** [0001 Recording Parts](docs/adr/0001-recording-parts.md) · [0002 Incremental Drive Sync](docs/adr/0002-incremental-drive-sync.md) · [0003 Review Generated Canon](docs/adr/0003-review-generated-canon.md) · [0004 Windows Distribution](docs/adr/0004-windows-installable-distribution.md)
- **Technical & QA Guides:** [Manual Pre-EXE Test Guide](docs/prueba-manual-antes-del-exe.md) · [Drive Desktop Distribution](docs/drive-desktop-distribution.md) · [Windows Release Roadmap](docs/windows-release-roadmap.md) · [Immediate Security Hardening](docs/reviews/security-immediate-hardening-20261112.md)
- **Legal & Privacy Notices:** [PRIVACY.md](PRIVACY.md) · [TERMS.md](TERMS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

---

## Current Status & Known Limitations

This application was developed iteratively with AI coding assistance and is currently in **private desktop evaluation**:

- **Localhost Single-User Design:** `RequestSecurityMiddleware` protects local browser sessions against foreign `Host`/`Origin` requests, but it is **not** multi-user authentication; do not expose the server directly to the public internet without adding proper authentication and user isolation.
- **AI Output Verification:** Speech transcripts and LLM-generated summaries or chronicles can contain omissions or attribution errors and should always be reviewed before sharing.
- **Credential Storage & Packaging:** OAuth tokens on the backend and provider API keys in browser storage are not yet encrypted with OS-native credential vaults (e.g., Windows DPAPI), and a reproducible standalone `.exe` installer with bundled native binaries (`FFmpeg`) remains on the roadmap.
- **Platform Scope:** Live per-process/loopback audio capture relies on Windows WASAPI hardware/driver support; Linux and macOS are not certified targets for desktop audio capture.

---

## License

This repository uses a **Private Evaluation License** ([LICENSE](LICENSE)) accompanied by [TERMS.md](TERMS.md), [PRIVACY.md](PRIVACY.md), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Source code is publicly visible on GitHub for technical inspection and portfolio review; redistribution, commercial exploitation, or public hosting as a service requires separate permission from the project maintainer. Third-party libraries retain their respective open-source licenses.
