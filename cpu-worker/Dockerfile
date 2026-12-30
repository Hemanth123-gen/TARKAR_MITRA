# Server CPU backup worker. Build context = repo root (it reuses the laptop worker's code as worker_shared).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_DISABLE_TELEMETRY=1 HF_HOME=/srv/hf \
    HF_HUB_OFFLINE=0 INDIC_MODEL_DIR=/models/indic STT_EN_DEVICE=cpu
WORKDIR /srv
COPY cpu-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# English model baked in at build time, so the running worker needs no internet
# (base is the one the server uses: STT_EN_MODEL=base in docker-compose.yml; small stays as a fallback)
RUN python -c "from faster_whisper import WhisperModel; [WhisperModel(m, device='cpu', compute_type='int8') for m in ('base', 'small')]"
COPY ai-worker/worker ./worker_shared
COPY cpu-worker/worker ./worker
# the shared code imports itself as `worker.*` (also inside functions): point those imports at worker_shared
RUN sed -i 's/from worker\./from worker_shared./g; s/from worker import/from worker_shared import/g' \
        $(grep -rl "from worker" worker_shared) \
    && ! grep -rn "from worker\.\|from worker import" worker_shared \
    && useradd --create-home --uid 10002 worker && mkdir -p /models && chown -R worker:worker /models /srv/hf
ENV HF_HUB_OFFLINE=1
USER worker
CMD ["python", "-m", "worker.main"]
