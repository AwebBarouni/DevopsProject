# Task API — DevOps end-to-end project

A small **to-do REST API** (Python / Flask, 99 lines) used to practise the full DevOps cycle:
**code → test → security scan → container → CI/CD → Kubernetes → observability.**

```
 developer ──push/PR──► GitHub ──► GitHub Actions pipeline
                                     1. test   (flake8 + pytest, 97% coverage)
                                     2. SAST   (Bandit + pip-audit)
                                     3. build  (Docker image + smoke test)
                                     4. DAST   (OWASP ZAP attacks the running API)
                                     5. publish(GitHub Container Registry + Docker Hub, main only)
                                     6. deploy (kind Kubernetes cluster + smoke test)

 Running service:  Task API ──/metrics──► Prometheus ──► Grafana dashboard
                       │ ──traces (OTLP)──► Jaeger
                       └──JSON logs on stdout──► docker logs / kubectl logs
```

## Project structure

| Path | What it is |
|------|------------|
| `app/main.py` | The REST API: routes, validation, error handling (99 lines) |
| `app/observability.py` | Metrics (Prometheus), JSON logs, tracing (OpenTelemetry) |
| `app/openapi.yaml` | API specification (also used by the DAST scan) |
| `tests/test_app.py` | 17 unit tests |
| `Dockerfile` | Multi-stage, non-root image running gunicorn |
| `docker-compose.yml` | API + Prometheus + Grafana + Jaeger |
| `monitoring/` | Prometheus config + pre-built Grafana dashboard |
| `k8s/` | Namespace, ConfigMap, Deployment, Service (+ kustomization) |
| `.github/workflows/ci-cd.yml` | The CI/CD pipeline |
| `scripts/traffic.py` | Generates traffic for the dashboard demo |
| `REPORT.md` | Final report (architecture, tools, lessons learned) |

## API

| Method | Path | Description | Success |
|--------|------|-------------|---------|
| GET | `/health` | Health check (used by Docker and K8s probes) | 200 |
| GET | `/tasks` | List tasks | 200 |
| POST | `/tasks` | Create a task `{"title": "...", "done": false}` | 201 |
| GET | `/tasks/{id}` | Get one task | 200 / 404 |
| PUT | `/tasks/{id}` | Update title and/or done | 200 / 400 / 404 |
| DELETE | `/tasks/{id}` | Delete a task | 204 / 404 |
| GET | `/metrics` | Prometheus metrics | 200 |
| GET | `/openapi.yaml` | OpenAPI spec | 200 |

### Examples (curl)

```bash
curl -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title": "Write the report"}'
# {"done": false, "id": 1, "title": "Write the report"}

curl http://localhost:8000/tasks
curl -X PUT http://localhost:8000/tasks/1 -H "Content-Type: application/json" -d '{"done": true}'
curl -X DELETE http://localhost:8000/tasks/1          # 204 No Content
curl -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title": ""}'
# 400 {"error": "title must be a non-empty string (max 200 chars)"}
curl http://localhost:8000/metrics | grep http_requests_total
```

PowerShell equivalent: `Invoke-RestMethod -Method Post -Uri http://localhost:8000/tasks -ContentType "application/json" -Body '{"title":"Write the report"}'`

Every response carries `X-Request-ID` and `X-Trace-ID` headers, so you can find the matching log line and trace.

## 1. Run locally (Python)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.main                      # http://localhost:8000
pytest --cov=app                        # run the tests
flake8 app tests                        # lint
bandit -r app -ll                       # SAST
pip-audit -r requirements.txt           # vulnerable dependencies
```

## 2. Run with Docker

```bash
docker build -t task-api:1.0.0 .
docker run -d -p 8000:8000 --name task-api task-api:1.0.0
docker logs -f task-api                 # structured JSON logs
```

Or pull the published image: `docker run -p 8000:8000 ghcr.io/awebbarouni/devopsproject:latest`

### Full stack with Docker Compose (API + monitoring)

```bash
docker compose up -d --build
python scripts/traffic.py               # generate some traffic
```

| URL | What |
|-----|------|
| http://localhost:8000 | the API |
| http://localhost:3000 | **Grafana** — dashboard "Task API" (admin / admin) |
| http://localhost:9090 | **Prometheus** — try query `rate(http_requests_total[1m])` |
| http://localhost:16686 | **Jaeger** — choose service `task-api`, click *Find Traces* |

Stop: `docker compose down`

## 3. Deploy on Kubernetes (minikube)

```bash
minikube start
minikube image build -t task-api:1.0.0 .     # build the image inside minikube
kubectl apply -k k8s/                         # namespace, configmap, deployment, service
kubectl -n task-api rollout status deployment/task-api
kubectl -n task-api get pods,svc
minikube service task-api -n task-api --url   # prints the URL to reach the API
kubectl -n task-api logs -f deployment/task-api
```

To use the Docker Hub image instead:
`kubectl -n task-api set image deployment/task-api task-api=ghcr.io/awebbarouni/devopsproject:latest`

Useful demo commands:
```bash
kubectl -n task-api delete pod -l app=task-api      # self-healing: a new pod is created
kubectl -n task-api rollout restart deployment/task-api   # zero-downtime rolling update
kubectl -n task-api describe deployment task-api    # probes, resources, security context
```

## 4. CI/CD (GitHub Actions)

File: `.github/workflows/ci-cd.yml`. Runs on every pull request and every push to `main`.

| Job | What it does | Fails the build when |
|-----|--------------|----------------------|
| `test` | flake8 + pytest with coverage | a test or lint rule fails |
| `sast` | Bandit (code) + pip-audit (dependencies) | medium/high issue or known CVE |
| `build` | `docker build`, runs the container, smoke tests it | container does not answer |
| `dast` | OWASP ZAP API scan against the running container | report only (download `zap-report` artifact) |
| `publish` | pushes `latest` + commit-sha tags to **ghcr.io** (and Docker Hub if configured), main only | login/push fails |
| `deploy` | creates a kind cluster, deploys `k8s/`, smoke tests through the Service | rollout or smoke test fails |

The image is published to **GitHub Container Registry**: `ghcr.io/awebbarouni/devopsproject` (uses the built-in `GITHUB_TOKEN`, no secret needed).
To also publish to **Docker Hub**, add the repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`
(Settings → Secrets and variables → Actions); the pipeline detects them automatically.

Reports (coverage, Bandit, ZAP) are downloadable from each run's **Artifacts** section.

## 5. GitHub workflow

Issues → one branch per task → Pull Request → peer review → merge. See [docs/github-workflow.md](docs/github-workflow.md).

## Limitations (on purpose, to keep the code small)

- Tasks are stored **in memory**: they disappear on restart, and each pod has its own copy.
  That is why there is 1 gunicorn worker and 1 replica. Next step: PostgreSQL or Redis, then `replicas: 3`.
- No authentication (would add API keys/JWT in a real service).
