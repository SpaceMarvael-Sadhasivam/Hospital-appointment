"""
Hospital Appointment Booking Voice Agent — Phase 1
===================================================
Deepgram STT + Deepgram TTS + asyncpg PostgreSQL

Changes from original:
- asyncpg pool initialised at startup, closed at shutdown
- Pool passed into HospitalAppointmentAgent
- agent.handle_input() is now awaited (async)
- Latency tracking placeholders added (activated in Phase 4)
"""

import os
import asyncio
from dotenv import load_dotenv

from hospital_agent.agent import HospitalAppointmentAgent
from memory.memory import ConversationMemory

from audio.recorder import SilenceRecorder
from audio.playback import AudioPlayer

from stt.deepgram_stt import DeepgramSTT
from tts.deepgram_tts import DeepgramTTS

from db.pool import init_pool, get_pool, close_pool

from metrics.tracker import MetricsBucket, LatencyTracker
from metrics.logger import log_conversation
import time


# ──────────────────────────────────────────────────────────────
# Environment
# ──────────────────────────────────────────────────────────────

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
if not DEEPGRAM_API_KEY:
    raise RuntimeError("DEEPGRAM_API_KEY not set in .env")


# ──────────────────────────────────────────────────────────────
# Voice Agent
# ──────────────────────────────────────────────────────────────

class HospitalVoiceAgent:
    def __init__(self):
        self.memory = ConversationMemory()
        self.memory.start_session("hospital_session_001")

        pool = get_pool()
        self.agent = HospitalAppointmentAgent(pool=pool, memory=self.memory)

        self.recorder = SilenceRecorder(
            start_timeout_ms=5000,
            silence_threshold=350.0,
            silence_duration_ms=900,
            max_record_ms=12000,
        )

        self.stt = DeepgramSTT(DEEPGRAM_API_KEY)
        self.tts = DeepgramTTS(DEEPGRAM_API_KEY)
        self.player = AudioPlayer(sample_rate=24000)

        self.no_response_count = 0

    # ──────────────────────────────────────────────────────────
    # TTS
    # ──────────────────────────────────────────────────────────

    async def speak(self, text: str, bucket: MetricsBucket = None) -> None:
        """Synthesize and play text. Splits on 'let me check' for natural pacing."""
        print(f"\n🤖 AGENT: {text}")

        lower = text.lower()
        trigger = "let me check"

        if trigger in lower:
            start = lower.find(trigger)
            sentence_end = text.find(".", start)

            if sentence_end != -1:
                sentence_end += 1
                first_part = text[:sentence_end].strip()
                rest = text[sentence_end:].strip()

                if bucket:
                    async with LatencyTracker("tts", bucket):
                        self.tts.synthesize_stream(first_part, self.player)
                else:
                    self.tts.synthesize_stream(first_part, self.player)
                
                await asyncio.sleep(0.8)

                if rest:
                    if bucket:
                        async with LatencyTracker("tts", bucket):
                            self.tts.synthesize_stream(rest, self.player)
                    else:
                        self.tts.synthesize_stream(rest, self.player)
                return

        if bucket:
            async with LatencyTracker("tts", bucket):
                self.tts.synthesize_stream(text, self.player)
        else:
            self.tts.synthesize_stream(text, self.player)

    # ──────────────────────────────────────────────────────────
    # STT
    # ──────────────────────────────────────────────────────────

    # listen_and_transcribe method removed, integrated directly into loop

    # ──────────────────────────────────────────────────────────
    # MAIN LOOP
    # ──────────────────────────────────────────────────────────

    async def run(self) -> None:
        print("=" * 60)
        print("🏥  CityCare Hospital — Appointment Voice Agent")
        print("=" * 60)

        await self.speak(
            "Hello, this is CityCare Hospital appointment desk. "
            "How may I help you today?"
        )

        while True:
            print("🎙️  Listening...")
            audio_bytes = self.recorder.record()

            # Start of latency measurements AFTER speech finishes
            bucket = MetricsBucket()
            turn_start = time.perf_counter()

            print("🧠 Transcribing...")
            async with LatencyTracker("stt", bucket):
                user_text = await self.stt.transcribe(audio_bytes)
                if isinstance(user_text, str):
                    user_text = user_text.strip()

            if not user_text:
                self.no_response_count += 1
                if self.no_response_count == 1:
                    await self.speak("Hello, can you hear me?", bucket=None)
                    continue
                if self.no_response_count >= 2:
                    print("👋 Call ended — no response.")
                    break
                continue

            self.no_response_count = 0
            print(f"\n👤 USER: {user_text}")

            # agent.handle_input is now async
            async with LatencyTracker("llm", bucket):
                response = await self.agent.handle_input(user_text)
                
            await self.speak(response, bucket)
            
            total_ms = (time.perf_counter() - turn_start) * 1000
            await log_conversation(
                pool=get_pool(),
                session_id="hospital_session_001",
                user_id=None,
                user_input=user_text,
                agent_response=response,
                bucket=bucket,
                total_ms=total_ms
            )


# ──────────────────────────────────────────────────────────────
# Entrypoint
# ──────────────────────────────────────────────────────────────

async def main() -> None:
    await init_pool()
    try:
        await HospitalVoiceAgent().run()
    finally:
        await close_pool()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Call ended.")
