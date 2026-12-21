# GitHub workflow: issues → branches → PRs → review → merge

## The 6 tasks (one issue + one branch + one PR each)

| # | Issue | Branch | Files |
|---|-------|--------|-------|
| 1 | Backend: Task REST API with unit tests | `feat/rest-api` | `app/`, `tests/`, `requirements*.txt` |
| 2 | Containerization: Dockerfile | `feat/docker` | `Dockerfile`, `.dockerignore` |
| 3 | Observability: compose + Prometheus/Grafana/Jaeger | `feat/observability` | `docker-compose.yml`, `monitoring/`, `scripts/traffic.py` |
| 4 | Kubernetes manifests | `feat/kubernetes` | `k8s/` |
| 5 | CI/CD with SAST + DAST | `feat/ci-cd-security` | `.github/workflows/ci-cd.yml` |
| 6 | Docs: README, report | `docs/readme-report` | `README.md`, `REPORT.md`, `docs/` |

The branches already exist locally (`git branch -a`). Each PR body contains `Closes #n`, so merging
the PR closes the issue automatically.

## Steps

```bash
gh auth login                         # once
bash scripts/github_setup.sh          # creates repo, issues, 6 PRs
# -> add DOCKERHUB_USERNAME / DOCKERHUB_TOKEN secrets in the repo settings
# -> ask a classmate to review one of your PRs, and review one of theirs
bash scripts/github_setup.sh merge    # merge the PRs in order 1 -> 6
```

After that, every push to `main` runs the full pipeline (including publish + deploy).

## Peer review (graded on the feedback YOU give)

Good review = **specific, constructive, respectful, with a reason and a suggestion**.
Use the "Files changed" tab, click a line, comment, then *Review changes → Comment / Approve / Request changes*.

Checklist to go through on a classmate's PR:
- Does the code do what the issue asks? Are there tests for it?
- Error handling: what happens with invalid input / missing resource?
- Security: secrets in code? container running as root? user input validated?
- Observability: are errors logged? are metrics labels low-cardinality?
- Dockerfile: multi-stage? pinned versions? `.dockerignore`?
- K8s: probes? resource limits?
- README: can I run it from the instructions alone?

Example comments (adapt them to the real code you review):

> **Dockerfile L1** — Nice and simple! Suggestion: the image runs as root. Adding
> `RUN useradd -u 10001 app` + `USER 10001` would limit damage if the app is compromised.

> **app.py L42** — `int(request.args["id"])` raises a 500 when `id` is not a number. Could we
> return a 400 with a clear message instead? A test for this case would be great too.

> **deployment.yaml** — There is no readinessProbe, so Kubernetes may send traffic before the app
> is started. Something like `httpGet: {path: /health, port: 8000}` would fix it.

> **metrics** — Using the raw URL path as a label (`/users/123`) creates one time series per user.
> Using the route template (`/users/<id>`) keeps cardinality low.

> Overall: clear structure and good README. Approving once the probe is added. 👍
