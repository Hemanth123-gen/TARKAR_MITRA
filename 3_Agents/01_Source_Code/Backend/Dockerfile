# Backend API image. Multi-arch base (works on laptop x86 and Oracle ARM).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY app ./app

# Run as a non-root user (plan: containers run as non-root)
RUN useradd --create-home --uid 10001 takrar \
    && mkdir -p /opa-data && chown takrar:takrar /opa-data
USER takrar

EXPOSE 8000
# Real client IP for per-IP rate limits: the API has no published port, only Caddy reaches it, and Caddy
# overwrites X-Forwarded-For with the real client address (incoming values from the internet are ignored).
# Live update streams stay open for minutes: on restart, wait at most 5 s for them (browsers reconnect).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", \
     "--timeout-graceful-shutdown", "5"]
