# ---------- Stage 1: install dependencies ----------
FROM python:3.13-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Stage 2: small runtime image ----------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp
# Run as a non-root user (security best practice)
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
WORKDIR /srv
COPY --from=builder /install /usr/local
COPY app/ ./app/
USER 10001
LABEL org.opencontainers.image.source="https://github.com/AwebBarouni/DevopsProject" \
      org.opencontainers.image.description="Task API - DevOps project"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=2)" || exit 1
# gunicorn = production WSGI server. 1 worker because tasks are stored in memory; threads handle concurrency.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "app.main:app"]
