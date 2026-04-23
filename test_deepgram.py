import os
import asyncio
from dotenv import load_dotenv
from stt.deepgram_stt import DeepgramSTT

load_dotenv()

async def test():
    stt = DeepgramSTT(os.getenv("DEEPGRAM_API_KEY"))
    
    # generate a dummy 1 second 16kHz wav file
    import io
    import wave
    import numpy as np
    
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        # 16000 samples = 1 sec
        data = np.zeros(16000, dtype=np.int16)
        wf.writeframes(data.tobytes())
        
    audio_bytes = wav_buffer.getvalue()
    print("Testing Deepgram STT...")
    try:
        # Wrap in timeout to prevent indefinite hang
        res = await asyncio.wait_for(
            asyncio.to_thread(stt.transcribe, audio_bytes), 
            timeout=10.0
        )
        print("Result:", repr(res))
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    asyncio.run(test())
