# Stages: tools (Python + uv, no project files), base (manifest + lockfile), dev, prod, migration.
FROM python:3.15-slim AS tools
# Playwright's driver (a bundled node) needs libatomic, which the slim image lacks.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/
# The virtualenv lives outside /app, so mounting the source over /app never hides it.
ENV UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/venv \
    PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

FROM tools AS base
COPY pyproject.toml uv.lock ./

# Development: every dependency, source mounted by compose (the worker does not reload).
FROM base AS dev
RUN uv sync --frozen --no-install-project
COPY . .
CMD ["python", "-m", "src.worker"]

# Production: runtime dependencies only, no tests, not root.
FROM base AS prod
RUN uv sync --frozen --no-install-project --no-dev
COPY alembic.ini ./
COPY src ./src
RUN find src -type d -name tests -prune -exec rm -rf {} + \
    && useradd --system --uid 10001 app
USER app
CMD ["python", "-m", "src.worker"]

# Applies the migrations and exits: the deploy runs it before moving the service.
FROM prod AS migration
CMD ["alembic", "upgrade", "head"]
