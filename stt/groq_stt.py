"""
Groq Speech-to-Text
"""
import os
import io
from groq import Groq

class GroqSTT:
    def __init__(self, api_key: str = None):
        self.client = Groq(api_key=api_key or os.getenv("GROQ_API_KEY"))

    def transcribe(self, audio_bytes: bytes) -> str:
        # Groq SDK expects a tuple for the file: (filename, bytes)
        transcription = self.client.audio.transcriptions.create(
            file=("audio.wav", audio_bytes),
            model="whisper-large-v3",
            response_format="text"
        )
        return transcription.strip()
