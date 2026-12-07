"""Check local monitoring with temporary credentials and a temporary API process."""

import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx


def main() -> None:
    for port in (8000, 9090, 3000):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    token = secrets.token_hex(32)
    owner = "monitor_" + uuid4().hex
    project = "monitor-smoke-" + uuid4().hex
    directory = Path(".cache")
    directory.mkdir(exist_ok=True)
    token_file = directory / f"monitor-{uuid4().hex}.txt"
    token_file.write_text(token, encoding="ascii")
    env = os.environ.copy()
    env["AGENT_USERS_JSON"] = json.dumps({owner: token})
    env["METRICS_TOKEN_FILE"] = f"./{token_file.as_posix()}"
    env["GRAFANA_ADMIN_PASSWORD"] = secrets.token_hex(24)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    backend = subprocess.Popen([sys.executable, "-m", "app.server"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    started = False
    try:
        subprocess.run(["docker", "compose", "-p", project, "--profile", "monitoring", "up", "-d", "prometheus", "grafana"], env=env, check=True, stdout=subprocess.DEVNULL)
        started = True
        with httpx.Client(timeout=3) as client:
            for _ in range(90):
                try:
                    grafana = client.get("http://127.0.0.1:3000/api/health")
                    targets = client.get("http://127.0.0.1:9090/api/v1/targets")
                    active = targets.json().get("data", {}).get("activeTargets", [])
                    if grafana.status_code == 200 and any(item["health"] == "up" for item in active):
                        print("Grafana is healthy and Prometheus successfully scrapes the authenticated API")
                        return
                except (httpx.HTTPError, ValueError):
                    pass
                if backend.poll() is not None:
                    raise RuntimeError("API process stopped")
                time.sleep(1)
            raise RuntimeError("Monitoring startup or metrics scrape timed out")
    finally:
        if started:
            subprocess.run(["docker", "compose", "-p", project, "--profile", "monitoring", "down", "--volumes"], env=env, check=False, stdout=subprocess.DEVNULL)
        backend.terminate()
        backend.wait(timeout=10)
        token_file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
