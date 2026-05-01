"""
SakhiAgent — the brain that wires audio <-> Gemini <-> memory <-> tools <-> GUI.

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
from core.stt_fallback import STTFallback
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


class SakhiAgent:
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
        self.offline_tts = OfflineTTS()  # lazy-inits pyttsx3, used as fallback voice
        self.vad = VoiceActivityDetector()
        self.stt = STTFallback(vad=self.vad)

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
        self._thread = threading.Thread(target=self._run_loop, name="sakhi-agent", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        # Just signal the loop to wind down. `_main()` checks `_stop_evt` and
        # exits naturally; that lets `run_until_complete` finish cleanly
        # instead of raising "Event loop stopped before Future completed."
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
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
        try:
            self._recorder = AudioRecorder()
            await self._recorder.start()

            self._gemini = GeminiAudioSession(
                on_audio=self._on_gemini_audio,
                on_text=self._on_gemini_text,
                on_turn_complete=lambda: self._set_state(AgentState.LISTENING),
            )
            try:
                await self._gemini.connect()
            except Exception as exc:  # noqa: BLE001
                # Gemini totally unavailable (no keys / all rate-limited).
                # Fall back to text-only Groq mode so typed messages still work.
                log.error(
                    "Gemini live session failed ({}). Voice disabled — "
                    "typed messages will route to Groq fallback.",
                    exc,
                )
                self._gemini = None

            self._wake = WakeWordListener(on_wake=self.toggle_listen)
            self._wake.start()

            if settings.proactive_enabled:
                self._heartbeat = Heartbeat(agent=self)
                self._heartbeat.start()

            self._set_state(AgentState.LISTENING)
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

            # Edge: Gemini just came back up — drop any partial STT buffer.
            if gemini_alive and not gemini_was_alive:
                self.stt.reset()
            gemini_was_alive = gemini_alive

            if gemini_alive:
                # Barge-in: if user starts speaking while Sakhi is talking, cut her off.
                if self.state == AgentState.SPEAKING and self.vad.is_speech(chunk):
                    self.player.stop()
                    self._set_state(AgentState.LISTENING)
                await self._gemini.send_audio(chunk)
                continue

            # ---- STT FALLBACK PATH ----
            # Skip mic frames while we are actively speaking through offline TTS,
            # otherwise the speaker bleed gets transcribed and we loop on ourselves.
            if self.state == AgentState.SPEAKING:
                continue

            utterance = self.stt.feed(chunk)
            if utterance:
                self._set_state(AgentState.THINKING)
                # Run blocking Google STT in an executor so the audio loop never stalls.
                text = await asyncio.get_running_loop().run_in_executor(
                    None, self.stt.transcribe, utterance
                )
                if text:
                    log.info("[STT fallback] heard: {}", text)
                    await self._on_text_input(text)
                else:
                    self._set_state(AgentState.LISTENING)

    async def _teardown(self) -> None:
        """Quiet shutdown — release mic, close Gemini, stop helper threads."""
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
        self.memory.remember(text, role="assistant")

    # ---------------- user inputs ----------------
    async def _on_user_trigger(self) -> None:
        # Called on wake-word or orb click. A nudge — let Gemini know to listen.
        self._set_state(AgentState.LISTENING)
        if self._gemini and self._gemini.is_alive:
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

        # Preferred path: live Gemini (audio + text reply through stream).
        if self._gemini and self._gemini.is_alive:
            await self._gemini.send_text(text)
            return

        # Fallback chain: Groq (fast, hosted) → Ollama (local). Both speak via
        # the offline TTS so the user still hears a reply when the live audio
        # session is down (e.g. all 4 Gemini keys rate-limited).
        reply = ""
        if self.groq.available:
            reply = await asyncio.get_running_loop().run_in_executor(
                None, self.groq.chat, text
            )
        if not reply and self.ollama.available:
            reply = await asyncio.get_running_loop().run_in_executor(
                None, self.ollama.chat, text
            )

        if reply:
            self._on_gemini_text(reply)
            self._set_state(AgentState.SPEAKING)
            # Block until the TTS finishes so we know when to flip the state
            # back to LISTENING. Done in an executor so the audio loop stays
            # responsive (it just skips mic frames while state==SPEAKING).
            await asyncio.get_running_loop().run_in_executor(
                None, self.offline_tts.say, reply
            )
            self._set_state(AgentState.LISTENING)
        else:
            log.warning("All LLM fallbacks unavailable — message not answered.")
            self._set_state(AgentState.ERROR)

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
