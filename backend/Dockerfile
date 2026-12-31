FROM python:3.15-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_SYSTEM_PYTHON=1 TIKTOKEN_CACHE_DIR=/opt/tiktoken
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
COPY requirements.txt .
RUN uv pip install --no-cache -r requirements.txt
# Bake the tokenizer vocabulary into the image so startup never needs the network.
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY seed_data ./seed_data
RUN useradd --system --uid 10001 --home /app app && mkdir -p /app/var && chown -R app /app/var
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
