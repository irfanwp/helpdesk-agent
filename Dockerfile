FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --locked --no-dev --all-extras

COPY knowledge_base ./knowledge_base
ENV HELPDESK_DB=/data/helpdesk.db PATH="/app/.venv/bin:$PATH"
VOLUME /data
EXPOSE 8000

CMD ["helpdesk-agent", "serve", "--host", "0.0.0.0", "--port", "8000"]
