# SlopGate broker — FastAPI + deterministic verifier core.
# Image referenced by the K8s manifests as slopgate/broker:latest.
# DOCKER STATUS (2 Dec 2026, measured): Docker CANNOT run in this VM.
# docker.io 29.1.3 installed, dockerd runs (vfs driver, no bridge
# networking, no overlayfs — the VM is inside a user namespace), but
# every container start fails with exit 125 (runc setns: operation not
# permitted). The image was therefore NOT built here; the stack is
# validated by review only. Build it on a machine with working Docker
# before shipping.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# git + ripgrep: the Evidence Agent shells out to both.
RUN apt-get update && apt-get install -y --no-install-recommends \
        git ripgrep bubblewrap \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY backend/data ./backend/data
# Demo repos (py-buggy, ts-buggy) MUST be in the image: the deployed
# live demo serves these presets, and without them every preset verdict
# comes back UNCONFIRMED (found 2 Dec 2026, DEPLOY.md).
COPY demo-repos ./demo-repos

WORKDIR /app/backend
EXPOSE 8000

# No secrets baked in. REDIS_URL / DATABASE_URL / OPENAI_API_KEY come
# from the environment (compose / K8s secrets).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=4)"

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
