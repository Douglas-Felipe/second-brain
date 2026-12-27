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
# Traduz os eventos do Lambda para HTTP. Fora da AWS, o arquivo não é usado.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1 /lambda-adapter /opt/extensions/lambda-adapter
USER 1000
CMD ["sh", "-c", "exec uvicorn --factory second_brain.main:api --host 0.0.0.0 --port $PORT --no-access-log"]
