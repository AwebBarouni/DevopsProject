"""Generate demo traffic so the Grafana dashboard and Jaeger have data.
Usage: python scripts/traffic.py [base_url] [count]   (default http://localhost:8000, 200)
"""
import json
import random
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
COUNT = int(sys.argv[2]) if len(sys.argv) > 2 else 200


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as res:  # nosec B310 - URL comes from the user running the script
            return res.status
    except urllib.error.HTTPError as err:
        return err.code


for i in range(COUNT):
    action = random.choice(["create", "list", "get", "update", "delete", "bad"])  # nosec B311 - not crypto
    task_id = random.randint(1, max(1, i))  # nosec B311
    status = {"create": lambda: call("POST", "/tasks", {"title": f"task {i}"}),
              "list": lambda: call("GET", "/tasks"),
              "get": lambda: call("GET", f"/tasks/{task_id}"),
              "update": lambda: call("PUT", f"/tasks/{task_id}", {"done": True}),
              "delete": lambda: call("DELETE", f"/tasks/{task_id}"),
              "bad": lambda: call("POST", "/tasks", {"title": ""})}[action]()
    print(f"{i:4d} {action:7s} -> {status}")
