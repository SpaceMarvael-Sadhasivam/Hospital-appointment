import sounddevice as sd
import numpy as np


class AudioPlayer:
    def __init__(self, sample_rate: int = 24000):
        self.sample_rate = sample_rate

    def play(self, audio_bytes: bytes):
        audio_np = np.frombuffer(audio_bytes, dtype=np.int16)
        sd.play(audio_np, samplerate=self.sample_rate)
        sd.wait()

    def play_stream(self, stream_iterator):
        """Play chunks of raw PCM linear16 audio as they arrive."""
        with sd.RawOutputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype='int16'
        ) as stream:
            buffer = b""
            for chunk in stream_iterator:
                if chunk:
                    buffer += chunk
                    # 16-bit audio requires chunks to be a multiple of 2 bytes
                    safe_len = len(buffer) - (len(buffer) % 2)
                    if safe_len > 0:
                        stream.write(buffer[:safe_len])
                        buffer = buffer[safe_len:]