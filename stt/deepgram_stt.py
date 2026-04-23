"""
Deepgram Speech-to-Text (Turn-based, non-streaming)
Compatible with current Deepgram SDK
"""

import asyncio
from deepgram import DeepgramClient, PrerecordedOptions


class DeepgramSTT:
    def __init__(self, api_key: str):
        self.client = DeepgramClient(api_key)

    def _sync_transcribe(self, audio_bytes: bytes) -> str:
        options = PrerecordedOptions(
            model="nova-2",
            smart_format=True,
            language="en",
        )

        response = self.client.listen.prerecorded.v("1").transcribe_file(
            {
                "buffer": audio_bytes,
                "mimetype": "audio/wav",
            },
            options,
        )

        return (
            response["results"]["channels"][0]["alternatives"][0]["transcript"]
        )

    async def transcribe(self, audio_bytes: bytes) -> str:
        """
        Transcribe audio bytes asynchronously with a timeout to prevent hanging.
        """
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._sync_transcribe, audio_bytes),
                timeout=10.0
            )
        except asyncio.TimeoutError:
            print("⚠️ Deepgram STT timed out after 10 seconds.")
            return ""
        except Exception as e:
            print(f"⚠️ Deepgram STT Error: {e}")
            return ""