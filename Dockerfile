# syntax=docker/dockerfile:1
FROM node:22-alpine AS page
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# npm picks the opencode binary for this processor; only that file is kept.
FROM node:22-slim AS opencode
ARG OPENCODE_VERSION=1.19.6
RUN npm install -g --no-audit --no-fund "opencode-ai@${OPENCODE_VERSION}" \
 && bin="$(find /usr/local/lib/node_modules/opencode-ai/node_modules -path '*/opencode-linux-*/bin/opencode' \
            ! -path '*musl*' ! -path '*baseline*' -type f | head -n1)" \
 && test -n "$bin" && cp "$bin" /opencode && /opencode --version

# The agent: no key, no internet, no host folders.
FROM python:3.12-slim AS agent
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1
RUN apt-get update && apt-get install -y --no-install-recommends ripgrep curl && rm -rf /var/lib/apt/lists/*
COPY --from=opencode /opencode /usr/local/bin/opencode
COPY runner/runner.py /app/runner.py
RUN useradd --system --uid 10001 agent
USER agent
EXPOSE 8090
CMD ["python", "/app/runner.py"]

# The page and the gateway: holds the key, forwards requests unchanged, keeps the record.
FROM python:3.12-slim AS web
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY outbox ./outbox
COPY samples ./samples
COPY --from=page /src/dist ./frontend/dist
RUN useradd --system --uid 10002 outbox && mkdir -p /app/my-files
USER outbox
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --start-interval=1s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/api/health', timeout=4)"
CMD ["python", "-m", "outbox.app"]
