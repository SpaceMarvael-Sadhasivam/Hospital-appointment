"""
Deepgram Text-to-Speech
REST streaming (deepgram-sdk 3.2.4)
Audio is delivered ONLY via response.stream
"""

from deepgram import DeepgramClient, SpeakOptions


class DeepgramTTS:
    def __init__(self, api_key: str):
        self.client = DeepgramClient(api_key)

    def synthesize_stream(self, text: str, player) -> None:
        """
        Convert text to speech and play chunks IMMEDIATELY as they download.
        """
        options = SpeakOptions(
            model="aura-asteria-en",
            encoding="linear16",
            sample_rate=24000,
        )

        response = self.client.speak.v("1").stream(
            {"text": text},
            options
        )
        
        # Pass the stream directly to the audio player
        player.play_stream(response.stream)
