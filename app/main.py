"""Task API - a tiny REST service (CRUD on to-do tasks) used to practise DevOps end-to-end."""
import os
import threading

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from app.observability import TASKS, instrument, log, metrics_response, tracer

app = Flask(__name__)
instrument(app)  # metrics + structured logs + tracing for every request
tasks, lock, next_id = {}, threading.Lock(), [1]  # in-memory storage (one pod = one store)


@app.errorhandler(HTTPException)
def http_error(err):
    return jsonify(error=err.description), err.code


@app.errorhandler(Exception)
def unhandled_error(err):
    log.error("unhandled error", exc_info=err, extra={"fields": {"path": request.path}})
    return jsonify(error="internal server error"), 500  # never leak the stack trace to clients


def validated_body(partial=False):
    """Return the cleaned JSON body, or stop the request with 400 if it is invalid."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400, "body must be a JSON object")
    title = body.get("title")
    if (title is not None or not partial) and (not isinstance(title, str) or not 0 < len(title.strip()) <= 200):
        abort(400, "title must be a non-empty string (max 200 chars)")
    if "done" in body and not isinstance(body["done"], bool):
        abort(400, "done must be a boolean")
    return {k: (v.strip() if k == "title" else v) for k, v in body.items() if k in ("title", "done")}


def find(task_id):
    if task_id not in tasks:
        abort(404, "task not found")
    return tasks[task_id]


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/metrics")
def metrics():
    return metrics_response()


@app.get("/openapi.yaml")
def openapi():
    return send_from_directory(os.path.dirname(__file__), "openapi.yaml", mimetype="text/yaml")


@app.get("/tasks")
def list_tasks():
    return jsonify(list(tasks.values()))


@app.post("/tasks")
def create_task():
    body = validated_body()
    with tracer.start_as_current_span("store_task"), lock:  # custom child span, visible in Jaeger
        task = {"id": next_id[0], "title": body["title"], "done": body.get("done", False)}
        tasks[task["id"]], next_id[0] = task, next_id[0] + 1
        TASKS.set(len(tasks))
    log.info("task created", extra={"fields": {"task_id": task["id"]}})
    return jsonify(task), 201


@app.get("/tasks/<int:task_id>")
def get_task(task_id):
    return jsonify(find(task_id))


@app.put("/tasks/<int:task_id>")
def update_task(task_id):
    task, body = find(task_id), validated_body(partial=True)
    with lock:
        task.update(body)
    return jsonify(task)


@app.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    with lock:
        find(task_id)
        del tasks[task_id]
        TASKS.set(len(tasks))
    return "", 204


if __name__ == "__main__":  # local dev only; in Docker/K8s gunicorn runs the app
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")))
