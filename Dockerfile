# ONE TRUTH (OTT) - self-hosted, project-agnostic test platform.
# Multi-stage keeps the runtime image small; the wheel is built once and reused.
FROM python:3.12-slim AS build

WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --upgrade pip build && python -m build --wheel

FROM python:3.12-slim

LABEL org.opencontainers.image.title="onetruth" \
      org.opencontainers.image.description="Auditable, project-agnostic test platform. No pass without proof." \
      org.opencontainers.image.licenses="MIT"

# Non-root by default: the container only needs to write inside the workspace.
RUN useradd --create-home --uid 10001 ott
RUN mkdir -p /work && chown -R ott:ott /work
WORKDIR /work

COPY --from=build /src/dist/*.whl /tmp/
RUN python -m pip install --no-cache-dir /tmp/*.whl && rm -f /tmp/*.whl

USER ott
ENV PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8

ENTRYPOINT ["ott"]
CMD ["doctor"]
