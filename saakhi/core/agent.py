"""
SaakhiAgent — the brain that wires audio <-> Gemini <-> memory <-> tools <-> GUI.

Runs its own asyncio event loop in a worker thread so the Qt main thread stays free.
"""
from __future__ import annotations

import asyncio
import threading
from enum import Enum
from typing import Callable

from audio.player import AudioPlayer
from audio.recorder import AudioRecorder
from audio.tts_offline import OfflineTTS
from audio.vad import VoiceActivityDetector
from config.settings import settings
from core.gemini_audio import GeminiAudioSession
from core.groq_client import GroqClient
from core.ollama_client import OllamaClient
from core.wake_word import WakeWordListener
from memory.diary import Diary
from memory.diary_intelligence import DiaryIntelligence
from memory.mem0_manager import Mem0Manager
from memory.sql_db import ChatHistory
from memory.vector_store import VectorStore
from proactive.heartbeat import Heartbeat
from utils.logger import log


class AgentState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    QUIET = "quiet"
    ERROR = "error"


class SaakhiAgent:
    """Life-cycle manager. Call `start()` once, `stop()` on shutdown."""

    def __init__(self) -> None:
        self.state: AgentState = AgentState.IDLE
        self.on_state_change: Callable[[AgentState], None] | None = None
        self.quiet_mode: bool = settings.quiet_mode_default

        self.history = ChatHistory()
        self.memory = Mem0Manager()
        self.vector = VectorStore()
        self.diary = Diary()
        self.diary_ai = DiaryIntelligence(self.diary)
        self.ollama = OllamaClient()
        self.groq = GroqClient()
        self.player = AudioPlayer()
        self.offline_tts = OfflineTTS() if settings.low_end_mode else None
        self.vad = VoiceActivityDetector()

        self._recorder: AudioRecorder | None = None
        self._gemini: GeminiAudioSession | None = None
        self._wake: WakeWordListener | None = None
        self._heartbeat: Heartbeat | None = None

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
        self._thread = threading.Thread(target=self._run_loop, name="saakhi-agent", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None

    def toggle_listen(self) -> None:
        """Triggered from GUI — user clicked the orb."""
        if not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._on_user_trigger(), self._loop)

    def toggle_quiet_mode(self) -> bool:
        """Flip do-not-disturb. Returns the new value."""
        self.quiet_mode = not self.quiet_mode
        log.info("Quiet mode -> {}", self.quiet_mode)
        # Visually reflect via state change
        self._set_state(AgentState.QUIET if self.quiet_mode else AgentState.LISTENING)
        return self.quiet_mode

    def send_text(self, text: str) -> None:
        """Send a typed message (for when the user doesn't want to talk)."""
        if not self._loop:
            return
        asyncio.run_coroutine_threadsafe(self._on_text_input(text), self._loop)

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
        self._recorder = AudioRecorder()
        await self._recorder.start()

        self._gemini = GeminiAudioSession(
            on_audio=self._on_gemini_audio,
            on_text=self._on_gemini_text,
            on_turn_complete=lambda: self._set_state(AgentState.LISTENING),
        )
        await self._gemini.connect()

        self._wake = WakeWordListener(on_wake=self.toggle_listen)
        self._wake.start()

        if settings.proactive_enabled:
            self._heartbeat = Heartbeat(agent=self)
            self._heartbeat.start()

        self._set_state(AgentState.LISTENING)
        await self._pump_audio()

    async def _pump_audio(self) -> None:
        assert self._recorder and self._gemini
        while not self._stop_evt.is_set():
            try:
                chunk = await asyncio.wait_for(self._recorder.queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue

            # Barge-in: if user starts speaking while Saakhi is talking, cut her off.
            if self.state == AgentState.SPEAKING and self.vad.is_speech(chunk):
                self.player.stop()
                self._set_state(AgentState.LISTENING)

            await self._gemini.send_audio(chunk)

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
        log.debug("[Saakhi] {}", text)
        self.history.add("assistant", text)
        self.memory.remember(text, role="assistant")

    # ---------------- user inputs ----------------
    async def _on_user_trigger(self) -> None:
        # Called on wake-word or orb click. A nudge — let Gemini know to listen.
        self._set_state(AgentState.LISTENING)
        if self._gemini:
            await self._gemini.send_text(" ")  # keep-alive nudge

    async def _on_text_input(self, text: str) -> None:
        if not text.strip():
            return
        self.history.add("user", text)
        self.memory.remember(text, role="user")
        # Background: extract mood/unresolved + auto-resolve "done" markers.
        # Runs in a worker thread so audio never waits on Gemini text calls.
        asyncio.get_running_loop().run_in_executor(
            None, self.diary_ai.process_user_turn, text
        )
        self._set_state(AgentState.THINKING)

        if self._gemini:
            await self._gemini.send_text(text)
        elif self.groq.available:
            reply = self.groq.chat(text)
            self._on_gemini_text(reply)
            if self.offline_tts and reply:
                # Low-end fallback path — offline speech so user still hears her.
                asyncio.get_running_loop().run_in_executor(
                    None, self.offline_tts.say, reply
                )
        elif self.ollama.available:
            reply = self.ollama.chat(text)
            self._on_gemini_text(reply)
            if self.offline_tts and reply:
                asyncio.get_running_loop().run_in_executor(
                    None, self.offline_tts.say, reply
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


__all__ = ["SaakhiAgent", "AgentState"]
