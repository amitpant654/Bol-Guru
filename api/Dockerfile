# Image tags verified 2026-11-27: docs/research/docker.md
FROM python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.8@sha256:5cc1805e2426484abca4ad46ea783bab281fdb225fd82d8ce6d66a81254bac85 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM base AS dev
RUN uv sync --frozen
COPY . .
COPY --from=content . /content
COPY --from=config . /config

FROM base AS runtime
# Supply chain (ADR-0011, `make audit`): no uv build cache in the image, no system pip (the app
# runs from /opt/venv; pip's vendored libraries were the only Python findings), and the Debian
# security fix Trivy reported for the base image (libzstd1, fixed in deb13u1).
RUN uv sync --frozen --no-dev --no-cache \
    && /usr/local/bin/python3 -m pip uninstall --yes pip \
    && apt-get update && apt-get install -y --no-install-recommends --only-upgrade libzstd1 \
    && apt-get clean && find /var/lib/apt/lists -mindepth 1 -delete \
    && useradd --system --no-create-home app
COPY . .
COPY --from=content . /content
COPY --from=config . /config
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
