# syntax=docker/dockerfile:1
# Image for the AI service. Dependencies come from uv.lock (PyTorch from its CPU-only index), installed
# in a first stage so the runtime image carries the virtualenv but not uv's cache.

FROM python:3.13-slim-bookworm AS build
RUN pip install --no-cache-dir uv==0.13.8
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first: this layer is reused until the lock file changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim-bookworm
# Security fixes for the base image's Debian packages; no pip at runtime (the app's packages are
# all in the copied virtualenv), so its vendored libraries can't be used or flagged.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip && rm -rf /usr/local/lib/python3.13/ensurepip \
    && useradd --create-home --uid 10001 app && install -d -o app -g app /home/app/.cache
COPY --from=build --chown=app:app /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HF_HOME=/home/app/.cache/huggingface
# Model calls run side by side on the request thread pool. Each one using every core made them
# compete: under load, four threads each answered faster (median 0.80 → 0.46 s at 60 users).
ENV OMP_NUM_THREADS=4
USER app
WORKDIR /home/app
EXPOSE 8000
CMD ["atlas-ai"]
