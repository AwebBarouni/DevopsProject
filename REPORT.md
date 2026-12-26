# Final Report — Task API DevOps Project

**Author:** Aweb Barouni   **Stack:** Python 3.13 · Flask · Docker · GitHub Actions · Kubernetes · Prometheus · Grafana · Jaeger

## 1. Architecture

The service is a REST API to manage to-do tasks (create, list, read, update, delete). It is
deliberately small (`app/main.py` is 99 lines) so the focus stays on the DevOps chain around it.

- **`app/main.py`** — routes, input validation (title 1–200 chars, `done` boolean), JSON errors.
  Unexpected errors return a generic 500 (no stack trace leaked) and are logged with the traceback.
- **`app/observability.py`** — plugs metrics, logs and tracing into every request with Flask
  `before_request` / `after_request` hooks, so the business code stays clean.
- **Storage** is an in-memory dictionary protected by a lock. This is the main simplification:
  it forces 1 gunicorn worker and 1 Kubernetes replica. A database would remove that limit.
- **Runtime:** gunicorn (production WSGI server, 1 worker × 4 threads) inside a Docker container.

## 2. Tools and workflow

| Area | Tool | Why |
|------|------|-----|
| Planning | GitHub Issues | 6 issues, one per task |
| Version control | Git + GitHub, branch per task, PRs | small reviewable changes, issue auto-closed by `Closes #n` |
| CI/CD | GitHub Actions | free, integrated with PRs |
| Tests / lint | pytest (17 tests, 97% coverage), flake8 | catch regressions and style issues |
| Container | Docker (multi-stage), Docker Compose | same artefact everywhere |
| Registry | GitHub Container Registry (+ Docker Hub when configured) | `ghcr.io/awebbarouni/devopsproject:latest` and `:<sha>` |
| Orchestration | Kubernetes (minikube locally, kind in CI) | probes, self-healing, rolling updates |

**Pipeline:** `test → sast → build → dast → publish → deploy`. Each stage needs the previous one,
so a failing test or a high-severity finding stops the image from ever being published or deployed.
The image is built **once** and passed between jobs as an artefact ("build once, deploy many").
The deploy job creates a real Kubernetes cluster (kind) in the runner, deploys the manifests,
waits for the rollout and calls the API through the Kubernetes Service.

## 3. Observability (the three pillars)

- **Metrics** — `/metrics` in Prometheus format: `http_requests_total{method,endpoint,status}`
  (counter), `http_request_duration_seconds` (histogram → p95 latency), `tasks_current` (gauge).
  The endpoint label uses the route template (`/tasks/<int:task_id>`) and not the real path to avoid
  high cardinality. Prometheus scrapes every 5 s; Grafana shows a provisioned dashboard
  (request rate, p95 latency, error rate, 4xx rate, tasks stored).
- **Logs** — one JSON object per line on stdout (12-factor): time, level, method, path, status,
  duration, `request_id`, `trace_id`. Errors include the traceback. Read with `docker logs` / `kubectl logs`.
- **Tracing** — OpenTelemetry auto-instruments Flask (one span per request) plus a custom child
  span `store_task`. Spans are exported over OTLP to Jaeger when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
  The `trace_id` is written in the logs and returned in the `X-Trace-ID` header, which links logs ↔ traces.

## 4. Security

- **SAST:** Bandit scans the Python source (fails on medium/high), pip-audit checks dependencies
  against known CVEs. Result: 0 issues, 0 vulnerable packages.
- **DAST:** OWASP ZAP *API scan* starts the real container and attacks every endpoint described in
  `openapi.yaml` (injection, headers, error leaks…). The most common ZAP findings for APIs (missing
  `X-Content-Type-Options`, `X-Frame-Options`, CSP, cache-control headers) are prevented by adding
  security headers to every response; the HTML report is kept as a pipeline artefact.
- **Hardening:** non-root user (UID 10001), slim base image, read-only root filesystem,
  all Linux capabilities dropped, no privilege escalation, CPU/memory limits, secrets only in
  GitHub Secrets, input validation, no stack traces sent to clients.

## 5. Kubernetes setup

`k8s/` contains a Namespace, a ConfigMap (config outside the image), a Deployment and a NodePort
Service (port 30080), applied with `kubectl apply -k k8s/`. The Deployment has a **readiness probe**
(no traffic until ready), a **liveness probe** (restart if stuck), resource requests/limits, a
RollingUpdate strategy with `maxUnavailable: 0` (zero downtime) and Prometheus scrape annotations.

## 6. Lessons learned

- Doing security and tests *in the pipeline* makes them automatic instead of forgotten.
- Observability must be designed in: adding the `trace_id` to logs makes debugging much faster.
- Metric labels must stay low-cardinality (route template, not raw URL).
- In-memory state and horizontal scaling do not mix: stateless services need external storage.
- Small PRs are much easier to review than one big commit.

**Next steps:** PostgreSQL for persistence, multiple replicas + HorizontalPodAutoscaler,
authentication, deploy to a managed cloud cluster, alerting rules in Prometheus.
