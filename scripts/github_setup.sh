#!/usr/bin/env bash
# One-time GitHub setup: creates the repo, the issues, and one Pull Request per task.
#   Step 1:  ./scripts/github_setup.sh          -> repo + issues + 6 PRs (open, waiting for review)
#   Step 2:  ask a classmate to review a PR, review theirs (see docs/github-workflow.md)
#   Step 3:  ./scripts/github_setup.sh merge    -> merges the PRs in order (1 -> 6)
# Needs: gh auth login   (and git repo already initialised by the project)
set -euo pipefail
REPO_NAME="${REPO_NAME:-task-api-devops}"

BRANCHES=(feat/rest-api feat/docker feat/observability feat/kubernetes feat/ci-cd-security docs/readme-report)
TITLES=(
  "Backend: Task REST API with unit tests"
  "Containerization: Dockerfile (multi-stage, non-root)"
  "Observability: docker compose with Prometheus, Grafana and Jaeger"
  "Kubernetes: Deployment, Service and ConfigMap manifests"
  "CI/CD: GitHub Actions pipeline with SAST (Bandit, pip-audit) and DAST (OWASP ZAP)"
  "Docs: README, final report and Q&A"
)

if [[ "${1:-}" == "merge" ]]; then
  for b in "${BRANCHES[@]}"; do
    echo ">> merging $b"
    gh pr merge "$b" --merge --delete-branch=false
  done
  git checkout main && git pull
  exit 0
fi

gh auth status >/dev/null
# 1) Create the GitHub repository and push main
if ! git remote get-url origin >/dev/null 2>&1; then
  gh repo create "$REPO_NAME" --public --source=. --remote=origin
fi
git push -u origin main

# 2) Labels + one issue per task (GitHub Issues = our task board)
gh label create task --color 1D76DB --description "Project task" 2>/dev/null || true
ISSUES=()
for i in "${!TITLES[@]}"; do
  url=$(gh issue create --title "${TITLES[$i]}" --label task \
        --body "Task $((i+1)) of the DevOps project. Delivered in branch \`${BRANCHES[$i]}\`.")
  ISSUES+=("${url##*/}")
  echo "issue #${ISSUES[$i]}: ${TITLES[$i]}"
done

# 3) Push each task branch and open its Pull Request (closes its issue when merged)
for i in "${!BRANCHES[@]}"; do
  b="${BRANCHES[$i]}"
  git push -u origin "$b"
  gh pr create --head "$b" --base main --title "${TITLES[$i]}" \
    --body "Closes #${ISSUES[$i]}

$(git log -1 --format=%b "$b")

PRs are stacked: merge them in order (1 -> 6)."
done
echo "Done. Open PRs: gh pr list   |  after reviews: ./scripts/github_setup.sh merge"
