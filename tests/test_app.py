import json
import logging

import pytest

from app import main, observability


@pytest.fixture
def client():
    main.tasks.clear()
    main.next_id[0] = 1
    return main.app.test_client()


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}


def test_create_and_get_task(client):
    res = client.post("/tasks", json={"title": "  Write report  "})
    assert res.status_code == 201
    assert res.get_json() == {"id": 1, "title": "Write report", "done": False}
    assert client.get("/tasks/1").get_json()["title"] == "Write report"
    assert len(client.get("/tasks").get_json()) == 1


@pytest.mark.parametrize("body", [None, [], {}, {"title": ""}, {"title": 5}, {"title": "x" * 201},
                                  {"title": "ok", "done": "yes"}])
def test_create_rejects_invalid_body(client, body):
    res = client.post("/tasks", data=json.dumps(body), content_type="application/json")
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_update_task(client):
    client.post("/tasks", json={"title": "a"})
    res = client.put("/tasks/1", json={"done": True})
    assert res.status_code == 200
    assert res.get_json() == {"id": 1, "title": "a", "done": True}
    assert client.put("/tasks/1", json={"done": "no"}).status_code == 400
    assert client.put("/tasks/99", json={"done": True}).status_code == 404


def test_delete_task(client):
    client.post("/tasks", json={"title": "a"})
    assert client.delete("/tasks/1").status_code == 204
    assert client.delete("/tasks/1").status_code == 404
    assert client.get("/tasks/1").status_code == 404


def test_unknown_route_returns_json_404(client):
    res = client.get("/does-not-exist")
    assert res.status_code == 404
    assert "error" in res.get_json()


def test_metrics_endpoint_counts_requests(client):
    client.get("/health")
    body = client.get("/metrics").get_data(as_text=True)
    assert 'http_requests_total{endpoint="/health",method="GET",status="200"}' in body
    assert "http_request_duration_seconds_bucket" in body


def test_tracing_and_security_headers(client):
    res = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert res.headers["X-Request-ID"] == "abc123"
    assert len(res.headers["X-Trace-ID"]) == 32 and res.headers["X-Trace-ID"] != "0" * 32
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["Cross-Origin-Resource-Policy"] == "same-origin"


def test_logs_are_json():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "request", None, None)
    record.fields = {"status": 200}
    entry = json.loads(observability.JsonFormatter().format(record))
    assert entry["message"] == "request" and entry["status"] == 200 and entry["level"] == "INFO"


def test_unhandled_error_returns_500(client, monkeypatch):
    monkeypatch.setattr(main, "tasks", None)  # force a crash inside list_tasks
    res = client.get("/tasks")
    assert res.status_code == 500
    assert res.get_json() == {"error": "internal server error"}


def test_openapi_spec_served(client):
    res = client.get("/openapi.yaml")
    assert res.status_code == 200
    assert b"openapi: 3.0.3" in res.data
