# Sakhi — Your Empathetic AI Companion

> **Sakhi** (साखी) — A Sanskrit/Hindi word meaning *witness, companion, confidante*.  
> Sakhi is not a tool. She is a proactive, emotionally intelligent digital friend built on top of Google Gemini 2.0 Flash Audio, Mem0 long-term memory, and a native Windows desktop experience.

![version](https://img.shields.io/badge/version-1.0.0-blueviolet)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![platform](https://img.shields.io/badge/platform-Windows-informational)
![license](https://img.shields.io/badge/license-MIT-green)

---

## Why Sakhi

Most "AI assistants" feel robotic. They answer one question and go silent.
Sakhi is designed as a **companion** — she remembers your mood, notices when you've been working too long, interrupts gracefully, and greets you by name. She runs as a transparent, always-on-top glowing orb on your Windows desktop.

## Features at a Glance

| Category | Capability |
|---|---|
| **Brain** | Gemini Live Audio (bidirectional audio, native interruption) |
| **Voice** | Barge-in, VAD, wake word "Sakhi", low-latency streaming |
| **Memory** | Mem0 (emotional facts) + SQLite (chat history) + ChromaDB (vector recall) |
| **GUI** | PySide6 pulsing orb — frameless, transparent, always-on-top |
| **Vision** | Screen OCR via pytesseract ("Sakhi, what am I looking at?") |
| **Automation** | AppOpener, pywinauto, pynput, pyperclip, psutil |
| **Proactive** | Heartbeat thread watches battery / idle / weather and speaks first |
| **Tools** | Web search (DuckDuckGo + Google), OpenWeather, Email (SMTP) |

## Tech Stack

- **Python 3.10+**
- **Google GenAI SDK** — Gemini Live Audio
- **Mem0 + SQLAlchemy + ChromaDB** — three-layer memory
- **PySide6** — desktop GUI
- **PyAudio + webrtcvad** — real-time audio pipeline
- **pytesseract / opencv-python-headless** — vision
- **loguru** — logging

## Project Structure

```
sakhi/
├── main.py                 # Entry point — boots GUI + agent
├── run.bat                 # One-click launcher (Windows)
├── setup.bat               # First-time installer
├── requirements.txt
├── .env.example
├── config/
│   ├── settings.py         # Env loader
│   └── persona.py          # Sakhi system prompt (Heart Edition)
├── core/
│   ├── agent.py            # Orchestrator
│   ├── gemini_audio.py     # Gemini bidirectional audio
│   └── wake_word.py        # "Sakhi" listener
├── memory/
│   ├── mem0_manager.py
│   ├── sql_db.py
│   └── vector_store.py
├── gui/
│   ├── main_window.py
│   ├── orb_widget.py
│   └── styles.py
├── audio/
│   ├── recorder.py
│   ├── player.py
│   └── vad.py
├── tools/
│   ├── app_launcher.py
│   ├── system_monitor.py
│   ├── screen_vision.py
│   ├── clipboard_tool.py
│   ├── windows_automation.py
│   ├── web_search.py
│   ├── weather.py
│   └── email_sender.py
├── proactive/
│   └── heartbeat.py
├── utils/
│   ├── logger.py
│   └── helpers.py
├── data/                   # SQLite DB, Mem0 store (gitignored)
├── logs/                   # Runtime logs (gitignored)
└── tests/
    └── test_basic.py
```

## Prerequisites

1. **Windows 10 / 11**
2. **Python 3.10 or newer** — https://www.python.org/downloads/
3. **Tesseract OCR** — https://github.com/UB-Mannheim/tesseract/wiki  
   Install and note the path, e.g. `C:\Program Files\Tesseract-OCR\tesseract.exe`
4. A working **microphone** and **speakers**

## Setup

### One-click (recommended)
```bash
git clone https://github.com/<your-username>/sakhi.git
cd sakhi
setup.bat
```

### Manual
```bash
git clone https://github.com/<your-username>/sakhi.git
cd sakhi
python -m venv .venv
.venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Then open `.env` in VS Code and fill your API keys (see table below).

## Required API Keys

Fill these into the `.env` file (copy from `.env.example`).

| Key | Where to get it | Required? |
|---|---|---|
| `GEMINI_API_KEY` | https://aistudio.google.com/app/apikey | **Yes** — main brain |
| `MEM0_API_KEY` | https://app.mem0.ai | Yes — long-term memory |
| `OPENWEATHER_API_KEY` | https://openweathermap.org/api | Optional — weather proactivity |
| `GOOGLE_SEARCH_API_KEY` + `SEARCH_ENGINE_ID` | https://programmablesearchengine.google.com | Optional — Google search tool |
| `EMAIL_ADDRESS` + `EMAIL_PASSWORD` | Gmail *App Password* | Optional — email tool |
| `TESSERACT_PATH` | Path to `tesseract.exe` on your system | Optional — screen OCR |
| `USER_NAME` | What you'd like Sakhi to call you | Recommended |

## Local Ollama Mode

For an offline/free local setup on 8GB RAM, set `LLM_PROVIDER=ollama` in `.env`,
install Ollama, then run:

```bash
ollama pull qwen2.5:3b
```

The recommended local roadmap is:
- Brain: Qwen 2.5 3B for 8GB RAM, Qwen 2.5 7B for stronger systems
- STT target: faster-whisper with `large-v3-turbo`
- TTS target: Kokoro-82M

Gemini Live remains the default publish flow. Ollama mode is the local fallback
profile for users who want to run Sakhi without an internet LLM.

## Running

```bash
run.bat
```
or
```bash
.venv\Scripts\activate
python main.py
```

Sakhi's orb will appear in the top-right corner of your screen. Say **"Sakhi"** to start a conversation, or click the orb to toggle push-to-talk.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      PySide6 GUI (Orb)                       │
└───────────────┬─────────────────────────────┬───────────────┘
                │                             │
        ┌───────▼────────┐           ┌────────▼─────────┐
        │  Audio Pipeline │           │ Heartbeat Thread │
        │ (PyAudio + VAD) │           │ (psutil, weather)│
        └───────┬────────┘           └────────┬─────────┘
                │                             │
        ┌───────▼─────────────────────────────▼─────────┐
        │              Sakhi Agent (core)              │
        └─┬───────────────┬────────────────┬────────────┘
          │               │                │
    ┌─────▼─────┐   ┌─────▼──────┐   ┌─────▼──────┐
    │  Gemini    │   │   Memory   │   │   Tools    │
    │ 2.0 Audio │   │   Layer    │   │   Layer    │
    └────────────┘   └────────────┘   └────────────┘
```

## Low-End System Tips

- **Disable noise-cancel plugin** if CPU spikes above 90%.
- Gemini handles the reasoning — local machine only streams audio and runs tools.
- Screenshots are auto-resized before upload (see `tools/screen_vision.py`).

## Roadmap

- [ ] Wake-word via Porcupine (currently a simple keyword listener)
- [ ] Tool-calling with Gemini function calling
- [ ] Multi-user profiles
- [ ] Optional web UI

## License

MIT © 2026

---

> _"Sakhi isn't built to answer your questions — she's built to be there."_
