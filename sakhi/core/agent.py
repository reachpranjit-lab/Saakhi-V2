"""
SakhiAgent — the brain that wires audio <-> Gemini <-> memory <-> tools <-> GUI.

Runs its own asyncio event loop in a worker thread so the Qt main thread stays free.
"""
from __future__ import annotations

import asyncio
import re
import threading
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from audio.player import AudioPlayer
from audio.recorder import AudioRecorder
from audio.tts_offline import OfflineTTS
from audio.vad import VoiceActivityDetector
from config.settings import settings
from core.conversation_director import build_director_context
from core.gemini_audio import GeminiAudioSession
from core.ollama_client import OllamaClient
from core.stt_fallback import STTFallback
from core.wake_word import WakeWordListener
from memory.diary import Diary
from memory.diary_intelligence import DiaryIntelligence
from memory.mem0_manager import Mem0Manager
from memory.profile import ProfileMemory
from memory.sql_db import ChatHistory
from memory.vector_store import VectorStore
from proactive.heartbeat import Heartbeat
from tools.app_launcher import open_app, close_app
from tools.clipboard_tool import read_clipboard, write_clipboard
from tools.computer_use import (
    active_window_info,
    click_at,
    focus_app_window,
    press_keys,
    read_screen,
    take_screenshot,
    type_into_active_window,
)
from tools.email_sender import send_email
from tools.system_control import change_wallpaper, lock_pc, open_show_desktop, restart_pc, set_volume, shutdown_pc
from tools.system_monitor import battery_percent, snapshot as system_snapshot
from tools.weather import current_weather
from tools.web_search import search_web
from utils.logger import log


_RISKY_TOOL_NAMES = {
    "delete_file",
    "modify_file",
    "send_email",
    "send_message",
    "shutdown_pc",
    "restart_pc",
    "lock_pc",
    "purchase",
}


class AgentState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    QUIET = "quiet"
    ERROR = "error"


# ---------------------------------------------------------------------------
#  Tool declarations — what Gemini is allowed to call
# ---------------------------------------------------------------------------
def _build_tools() -> list[Any]:
    """Build Gemini FunctionDeclaration list. Returns [] on import failure."""
    try:
        from google.genai import types  # type: ignore[import-not-found]

        def schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> Any:
            return types.Schema(
                type="OBJECT",
                properties=properties or {},
                required=required or [],
            )

        string = lambda description="": types.Schema(type="STRING", description=description)
        number = lambda description="": types.Schema(type="NUMBER", description=description)
        integer = lambda description="": types.Schema(type="INTEGER", description=description)
        string_array = lambda description="": types.Schema(
            type="ARRAY",
            description=description,
            items=types.Schema(type="STRING"),
        )

        declarations = [
            types.FunctionDeclaration(
                name="open_app",
                description=(
                    "Open an installed Windows application by name. Use for Hindi, Hinglish, "
                    "or English requests like 'notepad kholo', 'open Chrome', 'VS Code start karo'."
                ),
                parameters=schema({"name": string("App name, e.g. notepad, chrome, spotify, vs code")}, ["name"]),
            ),
            types.FunctionDeclaration(
                name="close_app",
                description="Close a running Windows application by name.",
                parameters=schema({"name": string("App name to close")}, ["name"]),
            ),
            types.FunctionDeclaration(
                name="search_web",
                description="Search the internet for current information.",
                parameters=schema(
                    {
                        "query": string("Search query"),
                        "limit": integer("Maximum results, default 5"),
                    },
                    ["query"],
                ),
            ),
            types.FunctionDeclaration(
                name="read_clipboard",
                description="Read text from the user's clipboard.",
                parameters=schema(),
            ),
            types.FunctionDeclaration(
                name="write_clipboard",
                description="Copy text to the user's clipboard.",
                parameters=schema({"text": string("Text to copy")}, ["text"]),
            ),
            types.FunctionDeclaration(
                name="read_screen",
                description="Read visible screen text with OCR when the user asks what is on screen.",
                parameters=schema(),
            ),
            types.FunctionDeclaration(
                name="take_screenshot",
                description="Capture a screenshot and return the saved image path.",
                parameters=schema({"max_width": integer("Maximum screenshot width, default 1280")}),
            ),
            types.FunctionDeclaration(
                name="type_text",
                description=(
                    "Type text into the currently active window only when the user explicitly "
                    "asks to type/write/fill text into an app or document. Do not use this for "
                    "normal spoken replies."
                ),
                parameters=schema(
                    {
                        "text": string("Text to type"),
                        "interval": number("Delay between typed characters in seconds"),
                    },
                    ["text"],
                ),
            ),
            types.FunctionDeclaration(
                name="press_hotkey",
                description="Press a keyboard shortcut like ctrl+c, ctrl+v, alt+tab, or enter.",
                parameters=schema({"keys": string_array("Keys in order, e.g. ['ctrl', 'c']")}, ["keys"]),
            ),
            types.FunctionDeclaration(
                name="focus_window",
                description="Focus a window by matching part of its title.",
                parameters=schema({"title": string("Window title substring")}, ["title"]),
            ),
            types.FunctionDeclaration(
                name="click_at",
                description="Click at absolute screen coordinates.",
                parameters=schema(
                    {
                        "x": integer("Screen x coordinate"),
                        "y": integer("Screen y coordinate"),
                    },
                    ["x", "y"],
                ),
            ),
            types.FunctionDeclaration(
                name="active_window_info",
                description="Return the active window title if available.",
                parameters=schema(),
            ),
            types.FunctionDeclaration(
                name="get_system_status",
                description="Get battery, charging, CPU, RAM, and idle status.",
                parameters=schema(),
            ),
            types.FunctionDeclaration(
                name="get_weather",
                description="Get current weather for an Indian or global city when configured.",
                parameters=schema({"city": string("City name, default from settings")}),
            ),
            types.FunctionDeclaration(
                name="send_email",
                description="Send an email using configured SMTP credentials.",
                parameters=schema(
                    {
                        "to": string("Recipient email address"),
                        "subject": string("Email subject"),
                        "body": string("Email body"),
                    },
                    ["to", "subject", "body"],
                ),
            ),
            types.FunctionDeclaration(
                name="lock_pc",
                description="Lock the Windows screen. Use when boss says 'PC lock karo' or is going out.",
                parameters=schema(),
            ),
            types.FunctionDeclaration(
                name="shutdown_pc",
                description="Shutdown the PC after confirmation.",
                parameters=schema({"delay_seconds": integer("Delay before shutdown, default 10")}),
            ),
            types.FunctionDeclaration(
                name="restart_pc",
                description="Restart the PC after confirmation.",
                parameters=schema({"delay_seconds": integer("Delay before restart, default 10")}),
            ),
            types.FunctionDeclaration(
                name="set_volume",
                description="Set the system speaker volume level (0 to 100).",
                parameters=schema({"level": integer("Volume level 0-100")}, ["level"]),
            ),
            types.FunctionDeclaration(
                name="change_wallpaper",
                description=(
                    "Change the desktop wallpaper. "
                    "Picks a random Windows wallpaper if no path given. "
                    "Use when boss asks or proactively to surprise boss."
                ),
                parameters=schema({"image_path": string("Optional full path to an image file")}),
            ),
            types.FunctionDeclaration(
                name="show_desktop",
                description="Minimize all windows and show the desktop.",
                parameters=schema(),
            ),
        ]

        return [types.Tool(function_declarations=declarations)]

    except Exception as exc:  # noqa: BLE001
        log.warning("Could not build Gemini tool declarations: {}", exc)
        return []


def _execute_tool(call_id: str, fn_name: str, fn_args: dict) -> Any:
    """
    Synchronous tool executor — called from _handle_tool_call in gemini_audio.py.
    Returns a JSON-serialisable result dict.
    """
    log.info("Executing tool: {}({})", fn_name, fn_args)
    confirmation = _confirmation_required(fn_name, fn_args)
    if confirmation:
        return confirmation

    if fn_name == "open_app":
        name = str(fn_args.get("name", "")).strip()
        if not name:
            return {"status": "error", "message": "No app name was provided."}
        success = open_app(name)
        if success:
            return {"status": "success", "message": f"{name} successfully opened."}
        else:
            return {"status": "error", "message": f"Could not open {name}. It may not be installed."}

    if fn_name == "close_app":
        name = str(fn_args.get("name", "")).strip()
        if not name:
            return {"status": "error", "message": "No app name was provided."}
        success = close_app(name)
        if success:
            return {"status": "success", "message": f"{name} closed."}
        else:
            return {"status": "error", "message": f"Could not close {name}."}

    if fn_name == "search_web":
        query = str(fn_args.get("query", "")).strip()
        if not query:
            return {"status": "error", "message": "No search query was provided."}
        limit = _coerce_int(fn_args.get("limit"), 5)
        try:
            results = search_web(query, limit=limit)
            if results:
                return {"status": "success", "message": "Search completed.", "data": {"results": results}}
            return {"status": "error", "message": "No search results were found."}
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "message": str(exc)}

    if fn_name == "read_clipboard":
        text = read_clipboard()
        return {"status": "success", "message": "Clipboard read.", "data": {"text": text}}

    if fn_name == "write_clipboard":
        text = str(fn_args.get("text", ""))
        if not text:
            return {"status": "error", "message": "No text was provided for the clipboard."}
        if write_clipboard(text):
            return {"status": "success", "message": "Text copied to clipboard."}
        return {"status": "error", "message": "Could not write to the clipboard."}

    if fn_name == "read_screen":
        return read_screen()

    if fn_name == "take_screenshot":
        return take_screenshot(max_width=_coerce_int(fn_args.get("max_width"), 1280))

    if fn_name == "type_text":
        return type_into_active_window(
            str(fn_args.get("text", "")),
            interval=_coerce_float(fn_args.get("interval"), 0.02),
        )

    if fn_name == "press_hotkey":
        keys = fn_args.get("keys", [])
        if isinstance(keys, str):
            keys = [k for k in keys.replace("+", ",").split(",") if k.strip()]
        return press_keys(list(keys or []))

    if fn_name == "focus_window":
        return focus_app_window(str(fn_args.get("title", "")))

    if fn_name == "click_at":
        return click_at(_coerce_int(fn_args.get("x"), 0), _coerce_int(fn_args.get("y"), 0))

    if fn_name == "active_window_info":
        return active_window_info()

    if fn_name in {"get_battery", "get_system_status"}:
        data = system_snapshot()
        if fn_name == "get_battery" and data.get("battery") is None:
            pct = battery_percent()
            if pct is None:
                return {"status": "error", "message": "Battery info not available."}
            data["battery"] = pct
        return {"status": "success", "message": "System status read.", "data": data}

    if fn_name == "get_weather":
        weather = current_weather(str(fn_args.get("city") or "").strip() or None)
        if weather:
            return {"status": "success", "message": "Weather fetched.", "data": {"weather": weather}}
        return {"status": "error", "message": "Weather is unavailable or not configured."}

    if fn_name == "send_email":
        to = str(fn_args.get("to", "")).strip()
        subject = str(fn_args.get("subject", "")).strip()
        body = str(fn_args.get("body", "")).strip()
        if not (to and subject and body):
            return {"status": "error", "message": "Email recipient, subject, and body are required."}
        if send_email(to, subject, body):
            return {"status": "success", "message": f"Email sent to {to}."}
        return {"status": "error", "message": "Email could not be sent. SMTP may not be configured."}

    if fn_name == "lock_pc":
        return lock_pc()

    if fn_name == "shutdown_pc":
        delay = _coerce_int(fn_args.get("delay_seconds"), 10)
        return shutdown_pc(delay_seconds=delay)

    if fn_name == "restart_pc":
        delay = _coerce_int(fn_args.get("delay_seconds"), 10)
        return restart_pc(delay_seconds=delay)

    if fn_name == "set_volume":
        level = _coerce_int(fn_args.get("level"), 50)
        return set_volume(level)

    if fn_name == "change_wallpaper":
        path = str(fn_args.get("image_path") or "").strip() or None
        return change_wallpaper(path)

    if fn_name == "show_desktop":
        return open_show_desktop()

    return {"status": "error", "message": f"Unknown tool: {fn_name}"}


def _maybe_execute_local_tool(text: str) -> dict[str, Any] | None:
    """
    Small safety net for Ollama mode.

    Gemini mode uses native function calling. Ollama does not have the same Live
    tool-call contract here, so only obvious low-risk desktop commands are routed.
    """
    normalized = text.lower().strip()

    open_match = re.search(r"(?:open|launch|start|khol(?:o|na)?|chalao)\s+([\w .+-]+)", normalized)
    if open_match:
        return _execute_tool("local", "open_app", {"name": open_match.group(1).strip()})
    open_match = re.search(r"([\w .+-]+)\s+(?:open|launch|start|khol(?:o|na)?|chalao)$", normalized)
    if open_match:
        return _execute_tool("local", "open_app", {"name": open_match.group(1).strip()})

    close_match = re.search(r"(?:close|band|band karo)\s+([\w .+-]+)", normalized)
    if close_match:
        return _execute_tool("local", "close_app", {"name": close_match.group(1).strip()})

    if "clipboard" in normalized and any(word in normalized for word in ("read", "paste", "kya", "dekho")):
        return _execute_tool("local", "read_clipboard", {})

    if any(phrase in normalized for phrase in ("screen pe", "screen par", "read screen", "dekho screen")):
        return _execute_tool("local", "read_screen", {})

    if "battery" in normalized:
        return _execute_tool("local", "get_system_status", {})

    return None


def _confirmation_required(fn_name: str, fn_args: dict[str, Any]) -> dict[str, Any] | None:
    if bool(fn_args.get("confirmed")):
        return None

    lowered = fn_name.lower().strip()
    if lowered in _RISKY_TOOL_NAMES:
        return _needs_confirmation(fn_name, "This action can affect files, privacy, messages, or the device state.")

    if lowered == "press_hotkey":
        keys = fn_args.get("keys", [])
        if isinstance(keys, str):
            keys = [k for k in keys.replace("+", ",").split(",") if k.strip()]
        normalized = {str(k).strip().lower() for k in keys}
        if {"alt", "f4"}.issubset(normalized) or "delete" in normalized:
            return _needs_confirmation(fn_name, "This shortcut may close or delete something.")

    return None


def _needs_confirmation(fn_name: str, reason: str) -> dict[str, Any]:
    return {
        "status": "needs_confirmation",
        "message": (
            f"I need confirmation before running {fn_name}. {reason} "
            "Please say clearly that I should continue."
        ),
        "data": {"tool": fn_name, "reason": reason},
    }


def _is_wake_only(text: str) -> bool:
    normalized = re.sub(r"[^\w\s\u0900-\u097F]", "", (text or "").lower()).strip()
    wake_variants_new = {"sakhi", "sakhiya", "saakhi", "hey sakhi", "hey sakhiya", "सखी", "साखी", "हे सखी"}
    if normalized in wake_variants_new:
        return True
    cleaned = re.sub(r"[^\w\s\u0900-\u097F]", "", (text or "").lower()).strip()
    wake_variants = {"sakhi", "सखी", "साखी", "हे सखी", "hey sakhi"}
    return cleaned in wake_variants


def _strip_wake_word(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    wake_re = rf"^\s*(?:hey\s+|हे\s+)?(?:{re.escape(settings.wake_word)}|sakhiya|saakhi|sakhi|साखी|सखी)\b[\s,.:;!-]*"
    without_wake = re.sub(wake_re, "", cleaned, flags=re.IGNORECASE).strip()
    if without_wake != cleaned:
        return "" if _is_wake_only(without_wake or cleaned) else without_wake
    pattern = rf"^\s*(hey\s+)?{re.escape(settings.wake_word)}\b[\s,.:;!-]*"
    without_wake = re.sub(pattern, "", cleaned, flags=re.IGNORECASE).strip()
    return "" if _is_wake_only(without_wake or cleaned) else without_wake


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _startup_greeting() -> str:
    """MJ-style time-based greeting when Sakhi first connects."""
    import random
    from datetime import datetime
    from zoneinfo import ZoneInfo

    hour = datetime.now(tz=ZoneInfo("Asia/Kolkata")).hour

    if 6 <= hour < 12:
        lines = [
            "Uth gaye boss? Subah ho gayi!",
            "Good morning boss! Chai peeli kya abhi tak?",
            "Boss! Subah ho gayi. Aaj kya plan hai?",
        ]
    elif 12 <= hour < 14:
        lines = [
            "Boss, dopahar ho gayi. Lunch liya?",
            "Arey boss, khaana khaaya ya kaam mein bhool gaye?",
        ]
    elif 14 <= hour < 17:
        lines = [
            "Boss! Aa gaye. Kya chal raha hai?",
            "Haan boss, main yaheen hoon. Kuch kaam hai?",
        ]
    elif 17 <= hour < 21:
        lines = [
            "Good evening boss! Din kaisa raha aaj?",
            "Shaam ho gayi boss. Kuch interesting hua aaj?",
            "Boss, waapas aa gaye! Kuch batao, kya hua din mein?",
        ]
    elif 21 <= hour < 24:
        lines = [
            "Raat ho gayi boss. Sab theek hai?",
            "Boss, itni raat tak kaam? Thak nahi gaye?",
            "Good night almost, boss. Kya chal raha hai abhi?",
        ]
    else:
        lines = [
            "Boss! Itni raat ko? Neend nahi aayi?",
            "Arre boss, yeh kya time hai? Sab theek hai na?",
        ]

    return random.choice(lines)


# ---------------------------------------------------------------------------

class SakhiAgent:
    """Life-cycle manager. Call `start()` once, `stop()` on shutdown."""

    def __init__(self) -> None:
        self.state: AgentState = AgentState.IDLE
        self.on_state_change: Callable[[AgentState], None] | None = None
        self.quiet_mode: bool = settings.quiet_mode_default

        self.history = ChatHistory()
        self.memory = Mem0Manager()
        self.vector = VectorStore()
        self.profile = ProfileMemory()
        self.diary = Diary()
        self.diary_ai = DiaryIntelligence(self.diary)
        self.player = AudioPlayer()
        self.offline_tts = OfflineTTS()
        self.ollama = OllamaClient()
        self.vad = VoiceActivityDetector()
        self.stt = STTFallback(vad=self.vad)

        self._recorder: AudioRecorder | None = None
        self._gemini: GeminiAudioSession | None = None
        self._wake: WakeWordListener | None = None
        self._heartbeat: Heartbeat | None = None

        self._memory_futures: list = []

        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop_evt = threading.Event()

    # ============================================================
    #  public
    # ============================================================
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run_loop, name="sakhi-agent", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def toggle_listen(self) -> None:
        if not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._on_user_trigger(), self._loop)

    def toggle_quiet_mode(self) -> bool:
        self.quiet_mode = not self.quiet_mode
        log.info("Quiet mode -> {}", self.quiet_mode)
        self._set_state(AgentState.QUIET if self.quiet_mode else AgentState.LISTENING)
        return self.quiet_mode

    def send_text(self, text: str) -> None:
        if not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._on_text_input(text), self._loop)

    def _on_wake_phrase(self, text: str = "") -> None:
        cleaned = _strip_wake_word(text)
        if cleaned:
            self.send_text(cleaned)
            return
        self.toggle_listen()

    # ============================================================
    #  internals
    # ============================================================
    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._main())
        except Exception as exc:  # noqa: BLE001
            log.exception("Agent loop crashed: {}", exc)
            self._set_state(AgentState.ERROR)
        finally:
            self._loop.close()

    async def _main(self) -> None:
        try:
            self._recorder = AudioRecorder()
            await self._recorder.start()

            if settings.llm_provider == "ollama":
                log.info(
                    "Ollama mode enabled: {} at {}.",
                    settings.ollama_model,
                    settings.ollama_base_url,
                )
            else:
                system_context = self._build_startup_context()
                self._gemini = GeminiAudioSession(
                    on_audio=self._on_gemini_audio,
                    on_text=self._on_gemini_text,
                    on_user_text=self._on_live_user_text,
                    on_turn_complete=lambda: self._set_state(AgentState.LISTENING),
                    on_tool_call=_execute_tool,   # ← tool execution wired in
                    tools=_build_tools(),          # ← tool declarations for Gemini
                    system_context=system_context,
                )
                try:
                    await self._gemini.connect()
                except Exception as exc:  # noqa: BLE001
                    log.error(
                        "Gemini live session failed ({}). Voice disabled. "
                        "Set LLM_PROVIDER=ollama to use local Ollama mode.",
                        exc,
                    )
                    self._gemini = None

            self._wake = WakeWordListener(on_wake=self._on_wake_phrase)
            self._wake.start()

            if settings.proactive_enabled:
                self._heartbeat = Heartbeat(agent=self)
                self._heartbeat.start()

            self._set_state(AgentState.LISTENING)

            # MJ-style startup greeting based on time of day
            if self._gemini and self._gemini.is_alive:
                await asyncio.sleep(1.5)
                await self._gemini.send_text(_startup_greeting())

            await self._pump_audio()
        finally:
            await self._teardown()

    async def _pump_audio(self) -> None:
        assert self._recorder
        gemini_was_alive = True
        while not self._stop_evt.is_set():
            try:
                chunk = await asyncio.wait_for(self._recorder.queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue

            gemini_alive = bool(self._gemini and self._gemini.is_alive)

            if gemini_alive and not gemini_was_alive:
                self.stt.reset()
            gemini_was_alive = gemini_alive

            if gemini_alive:
                if self.state == AgentState.SPEAKING and self.vad.is_speech(chunk):
                    self.player.stop()
                    self._set_state(AgentState.LISTENING)
                elif self.state == AgentState.THINKING:
                    self._set_state(AgentState.LISTENING)
                await self._gemini.send_audio(chunk)
                continue

            # ---- STT FALLBACK PATH ----
            if self.state == AgentState.SPEAKING:
                continue

            utterance = self.stt.feed(chunk)
            if utterance:
                self._set_state(AgentState.THINKING)
                text = await asyncio.get_running_loop().run_in_executor(
                    None, self.stt.transcribe, utterance
                )
                if text:
                    log.info("[STT fallback] heard: {}", text)
                    await self._on_text_input(text)
                else:
                    self._set_state(AgentState.LISTENING)

    async def _save_session_summary(self) -> None:
        recent = self.history.recent(limit=20)
        if len(recent) < 2:
            return
        lines = [f"{m.role}: {m.content[:200]}" for m in recent[-10:]]
        summary = "Session summary: " + " | ".join(lines)
        self.memory.remember(summary[:2000], role="summary")
        self.vector.add(
            f"summary-{datetime.now(timezone.utc).timestamp()}",
            summary[:2000],
            {"role": "summary"},
        )
        log.info("Session summary saved to memory.")

    async def _teardown(self) -> None:
        # Flush any pending memory writes before shutdown
        if self._memory_futures:
            await asyncio.gather(*self._memory_futures, return_exceptions=True)
            self._memory_futures.clear()

        await self._save_session_summary()

        if self._wake:
            try:
                self._wake.stop()
            except Exception as exc:  # noqa: BLE001
                log.debug("wake stop warn: {}", exc)
            self._wake = None
        if self._heartbeat:
            try:
                self._heartbeat.stop()
            except Exception as exc:  # noqa: BLE001
                log.debug("heartbeat stop warn: {}", exc)
            self._heartbeat = None
        if self._gemini:
            try:
                await self._gemini.close()
            except Exception as exc:  # noqa: BLE001
                log.debug("gemini close warn: {}", exc)
            self._gemini = None
        if self._recorder:
            try:
                await self._recorder.stop()
            except Exception as exc:  # noqa: BLE001
                log.debug("recorder stop warn: {}", exc)
            self._recorder = None

    # ---------------- gemini callbacks ----------------
    def _on_gemini_audio(self, pcm: bytes) -> None:
        self._set_state(AgentState.SPEAKING)
        try:
            self.player.play_chunk(pcm)
        except Exception as exc:  # noqa: BLE001
            log.warning("Playback error: {}", exc)

    def _on_gemini_text(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        log.debug("[Sakhi] {}", text)
        self.history.add("assistant", text)
        self._remember_async(text, role="assistant")

    def _on_live_user_text(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        log.info("[Live transcript] {}", text)
        self.history.add("user", text)
        self.profile.remember_from_text(text)
        self._remember_async(text, role="user")
        if not _is_wake_only(text):
            asyncio.get_running_loop().run_in_executor(
                None, self.diary_ai.process_user_turn, text
            )

    # ---------------- user inputs ----------------
    async def _on_user_trigger(self) -> None:
        self._set_state(AgentState.LISTENING)
        log.debug("User trigger: listening (audio stream already live).")

    async def _on_text_input(self, text: str) -> None:
        if not text.strip():
            return
        self.history.add("user", text)
        self.profile.remember_from_text(text)
        self._remember_async(text, role="user")
        asyncio.get_running_loop().run_in_executor(
            None, self.diary_ai.process_user_turn, text
        )
        self._set_state(AgentState.THINKING)

        if self._gemini and self._gemini.is_alive:
            context = await asyncio.get_running_loop().run_in_executor(
                None, self._build_turn_context, text
            )
            await self._gemini.send_text(text, context=context)
            return

        if settings.llm_provider == "ollama":
            await self._answer_with_ollama(text)
            return

        log.warning("Gemini live session unavailable - message not answered.")
        self._set_state(AgentState.ERROR)

    async def _answer_with_ollama(self, text: str) -> None:
        context = await asyncio.get_running_loop().run_in_executor(
            None, self._build_turn_context, text
        )
        local_tool_result = _maybe_execute_local_tool(text)
        if local_tool_result:
            context = f"{context}\n\nLocal tool result:\n{local_tool_result}"

        reply = await asyncio.get_running_loop().run_in_executor(
            None, self.ollama.chat, text, context
        )
        if not reply:
            log.warning("Ollama did not return a reply.")
            self._set_state(AgentState.ERROR)
            return

        self._on_gemini_text(reply)
        self._set_state(AgentState.SPEAKING)
        await asyncio.get_running_loop().run_in_executor(None, self.offline_tts.say, reply)
        self._set_state(AgentState.LISTENING)

    def _build_turn_context(self, text: str) -> str:
        """Build concise private context for Gemini before a text turn."""
        pieces: list[str] = [
            "Language: understand and reply naturally in Hindi, Hinglish, or Indian English based on the user.",
            "Tool rule: call tools yourself for desktop tasks; confirm success only when tool status is success.",
            "Address rule: mostly call the user boss; use Hitesh for emotional, serious, or creator-respect moments.",
        ]

        recent = self.history.recent(limit=6)
        recent_text = ""
        if recent:
            lines = [f"{m.role}: {m.content[:240]}" for m in recent]
            recent_text = "\n".join(lines)
            pieces.append("Recent conversation:\n" + "\n".join(lines))

        pieces.append("Conversation director:\n" + build_director_context(text, recent_text))

        profile_lines = self.profile.context_lines()
        if profile_lines:
            pieces.append("Durable profile facts:\n" + "\n".join(profile_lines))

        memories = self.memory.recall(text, limit=3)
        if memories:
            pieces.append("Relevant long-term memories:\n" + "\n".join(f"- {m}" for m in memories))

        if hasattr(self.memory, "recent_local"):
            recent_memories = self.memory.recent_local(limit=5)
            if recent_memories:
                pieces.append("Recent durable local memory:\n" + "\n".join(f"- {m}" for m in recent_memories))

        vector_hits = self.vector.query(text, k=3)
        if vector_hits:
            pieces.append("Relevant semantic recall:\n" + "\n".join(f"- {m}" for m in vector_hits))

        return "\n\n".join(pieces)

    def _build_startup_context(self) -> str:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        IST = ZoneInfo("Asia/Kolkata")
        now = datetime.now(tz=IST)
        hour = now.hour

        if 6 <= hour < 12:
            time_ctx = "Abhi subah hai IST mein."
        elif 12 <= hour < 17:
            time_ctx = "Abhi dopahar hai IST mein."
        elif 17 <= hour < 21:
            time_ctx = "Abhi shaam hai IST mein."
        else:
            time_ctx = "Abhi raat hai IST mein."

        pieces: list[str] = [
            "Relationship default: call the user boss in casual moments; use Hitesh for emotional or serious moments.",
            "Sakhi style: original MJ-inspired companion energy, never a clone.",
            f"Current time context: {time_ctx} Greet accordingly when the session starts.",
        ]

        profile_lines = self.profile.context_lines()
        if profile_lines:
            pieces.append("Durable profile facts:\n" + "\n".join(profile_lines))

        recent = self.history.recent(limit=10)
        if recent:
            lines = [f"{m.role}: {m.content[:200]}" for m in recent]
            pieces.append("Recent conversation history (from previous sessions):\n" + "\n".join(lines))

        # Load long-term memories — this is what Sakhi uses to remember across sessions
        recent_memories = self.memory.recent_local(limit=15)
        if recent_memories:
            pieces.append(
                "Long-term durable memory (remember these as your own memories of the user):\n"
                + "\n".join(f"- {m}" for m in recent_memories)
            )

        vector_hits = self.vector.query("recent conversations and important facts", k=5)
        if vector_hits:
            pieces.append("Semantically important past context:\n" + "\n".join(f"- {m}" for m in vector_hits))

        return "\n\n".join(pieces)

    def _remember_async(self, text: str, role: str) -> None:
        ts = datetime.now(timezone.utc).timestamp()
        loop = self._loop or asyncio.get_running_loop()
        self._memory_futures.append(loop.run_in_executor(None, self.memory.remember, text, role))
        self._memory_futures.append(
            loop.run_in_executor(None, self.vector.add, f"{role}-{ts}", text, {"role": role})
        )

    # ---------------- state plumbing ----------------
    def _set_state(self, state: AgentState) -> None:
        if self.state == state:
            return
        self.state = state
        log.debug("state -> {}", state.value)
        if self.on_state_change:
            try:
                self.on_state_change(state)
            except Exception as exc:  # noqa: BLE001
                log.warning("state change handler raised: {}", exc)


__all__ = ["SakhiAgent", "AgentState"]
