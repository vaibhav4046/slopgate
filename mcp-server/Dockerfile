# SlopGate MCP server — Docker image (SSE transport).
#
# Build from the REPO ROOT, because this image needs backend/ (the core
# package) as well as mcp-server/:
#   docker build -f mcp-server/Dockerfile -t slopgate-mcp .
#
# Run:
#   docker run --rm -p 8001:8001 slopgate-mcp
#
# Then point an MCP client at the SSE endpoint:
#   http://localhost:8001/sse
# (Claude Desktop/Code use stdio instead — see docs/mcp-client-setup.md.
# SSE exists for containers, where stdio is not available.)
#
# NOTE on validation (2 Dec 2026): Docker 27.3.1 IS installed on this
# machine and its daemon runs, so `docker build` was attempted here. It
# failed at the first step — pulling python:3.12-slim from Docker Hub
# ("TLS handshake timeout" to registry-1.docker.io), i.e. a registry
# network problem on this VM, not a Dockerfile error. The Dockerfile
# itself was validated by review + the SSE transport it runs was tested
# live on the host (mcp-server/test_sse.py: PASS). Before shipping, build
# it on a machine with Docker Hub access and check the /sse endpoint
# answers. Keep a .dockerignore at the repo root (excludes .venv,
# __pycache__, .git, data/) so the build context stays small.

FROM python:3.12-slim

# No build tools needed: mcp + pydantic + pytest are pure wheels.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Non-root user first, so copied files can be owned by it.
RUN groupadd -r slopgate && useradd -r -g slopgate -d /app slopgate

COPY backend/ ./backend/
COPY mcp-server/ ./mcp-server/
RUN pip install --no-cache-dir -r mcp-server/requirements.txt \
    && mkdir -p /app/mcp-server/data \
    && chown -R slopgate:slopgate /app

USER slopgate

EXPOSE 8001

# Liveness only: open a TCP connection to the SSE port. (No curl/wget in
# python:slim, and an SSE GET would hang on the event stream.)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import socket; socket.create_connection(('127.0.0.1', 8001), timeout=5).close()"

CMD ["python", "mcp-server/server.py", "--transport", "sse", "--host", "0.0.0.0", "--port", "8001"]
