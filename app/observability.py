"""Observability: the 3 pillars (traces, logs, metrics) plugged into a Flask app."""
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone

from flask import Response, g, request
from opentelemetry import trace
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

SERVICE_NAME = os.getenv("SERVICE_NAME", "task-api")

# ---------- 1. TRACING (OpenTelemetry) ----------
provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):  # e.g. http://jaeger:4318 -> spans are sent to Jaeger
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(SERVICE_NAME)


# ---------- 2. STRUCTURED LOGS (one JSON object per line on stdout) ----------
class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {"time": datetime.now(timezone.utc).isoformat(), "level": record.levelname,
                 "service": SERVICE_NAME, "message": record.getMessage(), **getattr(record, "fields", {})}
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), handlers=[handler])
logging.getLogger("werkzeug").setLevel(logging.WARNING)  # we write our own access log below
log = logging.getLogger(SERVICE_NAME)

# ---------- 3. METRICS (Prometheus) ----------
REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency in seconds", ["method", "endpoint"])
TASKS = Gauge("tasks_current", "Number of tasks currently stored")
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Cache-Control": "no-store",
                    "Cross-Origin-Resource-Policy": "same-origin",
                    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}


def metrics_response():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


def instrument(app):
    """Attach tracing + per-request metrics + JSON access logs to every request."""
    FlaskInstrumentor().instrument_app(app)  # one span per HTTP request, automatically

    @app.before_request
    def start_timer():
        g.start = time.perf_counter()
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex

    @app.after_request
    def observe(response):
        endpoint = request.url_rule.rule if request.url_rule else "unmatched"  # avoids label explosion
        duration = time.perf_counter() - g.start
        REQUESTS.labels(request.method, endpoint, response.status_code).inc()
        LATENCY.labels(request.method, endpoint).observe(duration)
        trace_id = format(trace.get_current_span().get_span_context().trace_id, "032x")
        log.info("request", extra={"fields": {
            "method": request.method, "path": request.path, "status": response.status_code,
            "duration_ms": round(duration * 1000, 2), "request_id": g.request_id, "trace_id": trace_id}})
        response.headers.update({"X-Request-ID": g.request_id, "X-Trace-ID": trace_id, **SECURITY_HEADERS})
        return response
