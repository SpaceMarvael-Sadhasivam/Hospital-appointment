# Hospital Appointment Booking Voice Agent

A Python voice agent for booking hospital appointments through a microphone-based conversation. The app records the user's speech, transcribes it with Deepgram STT, runs a rule-based appointment booking flow, speaks the response with Deepgram TTS, and stores confirmed appointments in `appointments.json`.

## What It Does

- Records microphone input until silence is detected.
- Transcribes speech using Deepgram `nova-2`.
- Guides the caller through appointment booking.
- Collects department, doctor, date, time slot, and patient name.
- Can answer consultation-fee questions for known doctors.
- Saves confirmed bookings to a local JSON file.
- Plays agent responses through Deepgram Aura TTS.

## Current Conversation Flow

```text
User speaks
  -> audio/recorder.py records WAV audio
  -> stt/deepgram_stt.py transcribes the WAV bytes
  -> hospital_agent/agent.py updates the booking state
  -> hospital_agent/availability.py provides doctors and slots
  -> hospital_agent/storage.py saves confirmed bookings
  -> tts/deepgram_tts.py converts the reply to audio
  -> audio/playback.py plays the response
```

The main entry point is `main.py`, which creates `HospitalVoiceAgent` and runs the loop.

## Project Structure

```text
.
|-- main.py                         # Voice-agent entry point
|-- appointments.json               # Local appointment storage
|-- requirements.txt                # Python dependencies
|-- verify_setup.py                 # Environment/setup checker
|-- audio/
|   |-- recorder.py                 # Silence-based microphone recording
|   `-- playback.py                 # PCM audio playback
|-- hospital_agent/
|   |-- agent.py                    # Rule-based appointment state machine
|   |-- availability.py             # Doctor, fee, and slot data
|   |-- intent.py                   # Intent and entity extraction helpers
|   |-- state.py                    # Conversation states
|   |-- storage.py                  # JSON appointment persistence
|   `-- response.py                 # Extra response templates
|-- memory/
|   `-- memory.py                   # Per-session conversation history
|-- stt/
|   `-- deepgram_stt.py             # Deepgram speech-to-text adapter
|-- tts/
|   |-- deepgram_tts.py             # Deepgram text-to-speech adapter
|   `-- local_tts.py                # Offline pyttsx3 adapter, not used by main.py
|-- llm/
|   `-- groq_client.py              # Legacy course-lead LLM code, not used by main.py
`-- tests/                          # Old course-lead tests; currently not aligned with this app
```

## Requirements

- Python 3.10 or newer recommended.
- A working microphone and speaker.
- A Deepgram API key.
- PortAudio support for `sounddevice`.

On Windows, if `sounddevice` cannot access audio devices, install the correct audio drivers and verify that your microphone is available to desktop applications.

## Setup

Create and activate a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
DEEPGRAM_API_KEY=your_deepgram_api_key_here
```

`main.py` only requires `DEEPGRAM_API_KEY`. The `GROQ_API_KEY` setting belongs to legacy code and is not needed for the current hospital appointment voice agent.

## Run

```powershell
python main.py
```

The agent starts with:

```text
Hello, this is the hospital appointment desk. How may I help you today?
```

Speak after the prompt. Recording stops when silence is detected, when no speech starts within the start timeout, or when the maximum recording time is reached.

## Example Booking

```text
Agent: Hello, this is the hospital appointment desk. How may I help you today?
User: I want to book an appointment with cardiology.
Agent: let me look the Available doctors in this department are Dr. Kumar, Dr. Mehta, Dr. Shah. Do you have a preferred doctor?

User: I want the most experienced doctor.
Agent: Dr. Kumar has 15 years of experience and is the most experienced doctor in this department. Would you like to book an appointment with Dr. Kumar?

User: Yes.
Agent: Dr. Kumar is available. Do you have a specific date you would like to visit?

User: Tomorrow.
Agent: Available slots on 2026-04-22 are 9:00 AM, 10:30 AM, 2:00 PM. Which one works?

User: 9 AM is fine.
Agent: May I have the patient's full name to confirm the booking?

User: Patient name is Rahul Sharma.
Agent: Your appointment is confirmed. Your appointment ID is APT-YYYYMMDDHHMMSS. We look forward to seeing you.
```

## Supported Booking Data

Doctor availability is stored in `hospital_agent/availability.py`.

Currently populated departments:

- `Cardiology`
- `General`

Cardiology doctors:

- `Dr. Kumar`, 15 years experience, 800 rupees
- `Dr. Mehta`, 8 years experience, 600 rupees
- `Dr. Shah`, 4 years experience, 400 rupees

General doctors:

- `Dr. Sharma`, 12 years experience, 500 rupees
- `Dr. Verma`, 6 years experience, 350 rupees

## Configuration

Main voice settings are defined in `main.py`:

```python
SilenceRecorder(
    start_timeout_ms=5000,
    silence_threshold=350.0,
    silence_duration_ms=900,
    max_record_ms=12000,
)
```

Audio settings:

- Recording sample rate: `16000`
- Playback sample rate: `24000`
- STT model: Deepgram `nova-2`
- TTS model: Deepgram `aura-asteria-en`

## Appointment Storage

Confirmed appointments are appended to `appointments.json`:

```json
{
  "appointment_id": "APT-20260421143000",
  "patient_name": "Rahul Sharma",
  "doctor": "Dr. Kumar",
  "department": "Cardiology",
  "date": "2026-04-22",
  "time": "9:00 AM",
  "status": "CONFIRMED"
}
```

## Troubleshooting

Check that your `.env` file exists and contains:

```env
DEEPGRAM_API_KEY=your_deepgram_api_key_here
```

List available audio devices:

```powershell
python -c "import sounddevice as sd; print(sd.query_devices())"
```

Common issues:

- Empty transcription: check microphone permissions, input volume, and Deepgram key.
- No playback: check speaker output device and `sounddevice` installation.
- `DEEPGRAM_API_KEY not set in .env`: create `.env` in the same folder as `main.py`.
- Doctor not found: the selected doctor must exist in `hospital_agent/availability.py`.

## Current Limitations

- The active booking flow is rule-based; `llm/groq_client.py` is not used by `main.py`.
- `tests/test_lead_qualification.py` still targets the old course lead qualification project and needs to be rewritten for this hospital agent.
- Reschedule and cancellation states exist in `hospital_agent/state.py`, but the active flow does not implement them yet.
- Department extraction recognizes more names than the availability table currently contains.
- Appointment data is stored in a local JSON file, not a database.

## Development Notes

To add a new department or doctor, edit `AVAILABILITY` in `hospital_agent/availability.py`.

To add new booking language, update the extractor helpers in `hospital_agent/intent.py`.

To change the voice or sample rate, update `tts/deepgram_tts.py` and keep `AudioPlayer(sample_rate=24000)` in sync with the TTS output.
