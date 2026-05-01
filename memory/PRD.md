# Saakhi — Product Requirements Document

## Original Problem Statement
User requested a complete production-ready Python project called **Saakhi** (a JARVIS/MONA style AI assistant), structured professionally so it can be pushed to Git and cloned into VS Code. Credentials go into `.env` manually by user.

## User Choices
1. Windows desktop AI assistant (PySide6 GUI + Voice + Local LLM + Windows automation) — exactly per docx
2. Hybrid LLM — Ollama local fallback + Gemini `gemini-2.0-flash-exp-audio-preview-09-2024` primary
3. Full voice — LiveKit-style bidirectional with wake word + TTS/STT
4. Wake word: "Saakhi", human-like conversation
5. Complete production project files

## Architecture
- **Brain**: Gemini 2.0 Flash Audio (bidirectional via google-genai Live API) with Ollama fallback
- **Memory**: 3 layers — Mem0 (emotional), SQLAlchemy/SQLite (chat history), ChromaDB (vector recall)
- **Voice pipeline**: PyAudio recorder + webrtcvad + PyAudio player with barge-in
- **GUI**: PySide6 frameless transparent always-on-top pulsing orb
- **Wake word**: SpeechRecognition-based keyword spotter in background thread
- **Proactive**: Heartbeat thread watches battery, idle, weather → speaks first
- **Tools**: AppOpener, psutil, pytesseract OCR, pyperclip, pywinauto, web search (Google CSE + DuckDuckGo), OpenWeather, SMTP email

## Implemented (Feb 2026)
- 46 files across 9 modules (config, core, memory, gui, audio, tools, proactive, utils, tests)
- Full type-hinted Python 3.10+
- Persona system prompt (Saakhi "Heart Edition")
- `.env.example`, `setup.bat`, `run.bat` for one-click Windows setup
- Graceful degradation: each external service (Mem0, Chroma, Ollama, OpenWeather, Tesseract) works or no-ops cleanly if keys missing
- Lint-clean (ruff), all files compile

## Next Action Items (P1 / P2)
- P1: Real tool-calling integration (Gemini function declarations for open_app / read_clipboard / screen OCR)
- P1: Porcupine wake-word (more reliable than cloud-based SpeechRecognition)
- P2: Installer script (`pyinstaller` → single .exe)
- P2: System tray icon + settings window
- P2: Multi-language TTS voice switching
