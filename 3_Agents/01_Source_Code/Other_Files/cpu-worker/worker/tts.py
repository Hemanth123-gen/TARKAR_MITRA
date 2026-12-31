"""CPU text-to-speech: not served through this worker. Piper voices run inside the API (backend/app/voice/tts.py) and
fixed prompts are pre-recorded, so replies never wait for a worker."""
