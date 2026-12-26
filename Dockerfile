FROM ghcr.io/astral-sh/uv:0.13.8 AS uv

FROM node:24-slim AS interface
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npx vite build

FROM python:3.13-slim
ENV UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1 PATH=/app/.venv/bin:$PATH PORT=8000
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-editable
COPY --from=interface /frontend/dist ./static
ENV STATIC_DIR=/app/static
USER 1000
CMD ["sh", "-c", "exec uvicorn --factory second_brain.api:production_app --host 0.0.0.0 --port $PORT --no-access-log"]
