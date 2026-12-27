# Voice pipeline

Citizens can speak their complaint in Marathi, Hindi or English on the web app (`/chat`, mic button).
Rule from the plan: **the reply voice never waits for the LLM.** The next question is chosen by plain code and
played from pre-recorded audio; the AI only builds the draft, in parallel, which the citizen checks on screen.

## Flow for one turn

| Step | Where | What |
|---|---|---|
| 1 | Browser | Mic → AudioWorklet → 16 kHz mono PCM16, 20 ms frames → WebSocket `/api/v1/voice/session?lang=` (echo cancellation on) |
| 2 | Server (API) | **Silero VAD v6.3** marks speech (32 ms windows, < 1 ms each) |
| 3 | Server | After 600 ms of silence **Smart Turn v3.2** (Marathi + Hindi supported) checks if the sentence is finished; again at 800 ms (600 ms, not 200 ms, because people pause ~0.3 s between sentences of one complaint: 22 of 45 test clips were cut at 200 ms, 1 of 45 at 600 ms); forced end at 900 ms so the first reply sound stays within 1 s; or the citizen presses "done" |
| 4 | Server | **Instant acknowledgement** ("ठीक आहे") from the audio cache: the first sound of the reply |
| 5 | Worker hub | Speech-to-text on the **laptop worker** (mTLS link): **IndicConformer 600M** (full-precision fp32 encoder on the laptop CPU, own loader, Marathi/Hindi) or **faster-whisper small** (float16 on the laptop GPU, CPU fallback, English, with a Nanded place-name hint). It **starts early**: at 128 ms of silence the turn's final audio is already known (speech + 100 ms), so speech-to-text runs while Smart Turn decides; the result is used only if the finished turn's audio is byte-for-byte the same. Speech-to-text has its own worker slots (never waits behind a draft). If the laptop is off: the **server CPU backup worker** (int8 models, no early start). If neither: "please type" |
| 6 | Server | `dialogue_manager.py` (no LLM) asks only for what is missing: problem → place (taluka/village/ward) → since when; each at most once; max 4 turns. A turn that is only a greeting ("नमस्कार", "hello") gets a greeting back (once). Then it asks the citizen's **name** once; the name is kept apart and never goes into the complaint text the AI reads |
| 7 | Server | Next question played from the audio cache (24 clips, Indic Parler-TTS, generated once) |
| 8 | Server | After the name: "please wait" + the Intake agent builds the **same draft as a typed complaint** |
| 9 | Server + browser | The draft is **read aloud** (`readback.py`, built by code from the official category/department lists, Piper voice): problem type, taluka, which department(s), "check the screen, type your mobile number and tap Submit". Sensitive complaints (women/child safety, confidential medical) are never read aloud. The spoken name is pre-filled on the form (the citizen can correct it); the mobile number is typed and the citizen taps **Submit**. No free-form AI chat on the voice line (speed + safety) |

Dynamic text (rare, e.g. a ticket number) uses **Piper** voices (mr_IN google, hi_IN rohan, en_US lessac) through
sherpa-onnx 1.13.8 on the server CPU.

## Privacy and safety
- Each turn's audio + transcript is stored **encrypted** (`voice_recordings`), linked to the ticket on confirm and
  **deleted after 30 days** by the hourly `voice_retention` job (audited, uses the demo clock).
- Audio goes only to our own workers over mTLS; nothing is sent to any outside service.
- Only our own site may open the voice line (Origin check); sessions are rate-limited per IP; frames, turns and
  session length are capped.
- Speech-to-text loads models from the local copy first (no internet call at start-up).

## Measured (tests/voice/run_voice_eval.py, 45 clips streamed in real time)
See `tests/voice/results/voice_eval.json` after a run. Test set: 30 real human clips (Google FLEURS, CC-BY 4.0)
for accuracy + 15 generated complaint clips (Indic Parler-TTS, some with road/fan noise) for the full flow.
Latency is measured on the server from the citizen's last speech frame; the network to the phone (~25–45 ms from
Nanded to Mumbai) and playback start come on top.

### 27 Dec speed-up (commit eb11024): same or better accuracy, next question ~3 s -> ~1.6 s on production
Accuracy on IDENTICAL turn audio (word error rate; letters for Marathi):

| Set | Before (int8 CPU) | Now |
|---|---|---|
| Hindi real / generated | 0.155 / 0.048 | **0.077 / 0.014** |
| Marathi real (words / letters) | 0.130 / 0.044 | 0.150 / **0.044** (same letters; 2 one-letter word changes each way) |
| Marathi generated | 0.130 | **0.091** |
| English real / generated | 0.105 / 0.046 | **0.098 / 0.046** (GPU float16 = full float32 result) |

Production, test client on the Mumbai server (`voice_eval_prod_from_server.json`): first reply sound p50 ~780 ms,
max 932 ms (45/45 under 1 s); speech-to-text p50 ~180 ms (English) / ~400 ms (Marathi, Hindi); next question
p50 ~1.6 s. The rest of that 1.6 s is the round trip from Mumbai to the laptop worker over the laptop's internet
(0.2-0.5 s per round trip on home broadband, with spikes of 2-5 s); on the local stack (no internet) the next
question comes ~0.7 s after the last word. Tried and rejected: whisper beam 5 (worse), large-v3-turbo (better on
real voices, worse on generated ones, 3-20x slower and nearly fills the 6 GB GPU beside the LLM).

## Files
`backend/app/voice/` (vad, smart_turn, gateway, dialogue_manager, stt, tts, audio_cache, prompts, websocket),
`backend/app/api/v1/voice.py`, `ai-worker/worker/stt/`, `cpu-worker/`, `scripts/generate_prompt_audio.py`,
`scripts/fetch_voice_models.py`, `scripts/voice_testset/build_testset.py`, `tests/unit/test_voice.py`,
`tests/scenarios/test_live_voice.py`.
