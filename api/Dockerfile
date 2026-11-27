# Image tags verified 2026-11-27: docs/research/docker.md
FROM python:3.14.10-slim-trixie AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv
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
RUN uv sync --frozen --no-dev && useradd --system --no-create-home app
COPY . .
COPY --from=content . /content
COPY --from=config . /config
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
