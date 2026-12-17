FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
# Lock con hashes (SECURITY-10): falla si un paquete no coincide.
RUN pip install --require-hashes -r requirements.txt

COPY . .
RUN useradd -m app && chown -R app /app
USER app

EXPOSE 8000
# ASGI (HTTP + WebSocket). Escalar con más réplicas detrás del balanceador;
# el estado compartido vive en Postgres/Redis, no en el proceso.
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers"]
