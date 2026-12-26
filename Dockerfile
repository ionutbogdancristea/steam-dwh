FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim
WORKDIR /extract-app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY src ./src
CMD ["python", "src/extract/steam.py"]