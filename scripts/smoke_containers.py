"""Exercise application containers using a disposable Compose project and database."""

import json
import os
import secrets
import socket
import subprocess
import time
from uuid import uuid4

import httpx


def main() -> None:
    for port in (65432, 16333, 8000, 8080, 41241):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    project = "app-smoke-" + uuid4().hex
    owner = "smoke_" + uuid4().hex
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env.update({"POSTGRES_DB": "smoke_db", "POSTGRES_USER": "smoke_user", "POSTGRES_PASSWORD": "smoke_password", "POSTGRES_PORT": "65432", "QDRANT_PORT": "16333", "AGENT_USERS_JSON": json.dumps({owner: token})})
    compose = ["docker", "compose", "-p", project, "--profile", "app"]
    try:
        subprocess.run([*compose, "up", "-d", "--wait", "postgres", "qdrant"], env=env, check=True)
        subprocess.run([*compose, "run", "--rm", "--no-deps", "backend", "python", "-m", "alembic", "upgrade", "head"], env=env, check=True)
        subprocess.run([*compose, "up", "-d", "--no-deps", "backend", "frontend", "a2a"], env=env, check=True)
        with httpx.Client(base_url="http://127.0.0.1:8080", headers={"Authorization": f"Bearer {token}"}, timeout=3) as client:
            for _ in range(90):
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Application containers did not become ready")
            assert client.get("/").status_code == 200
            response = client.post("/api/documents", json={"title": "Synthetic container test", "content": "A local test"})
            response.raise_for_status()
            document_id = response.json()["id"]
            assert client.get(f"/api/documents/{document_id}").status_code == 200
            assert client.delete(f"/api/documents/{document_id}").status_code == 204
            for _ in range(30):
                try:
                    card = client.get("http://127.0.0.1:41241/.well-known/agent-card.json")
                    if card.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("A2A container did not become ready")
            assert card.json()["name"] == "Local word-count agent"
            print("Container health, frontend proxy and authenticated CRUD passed")
    finally:
        subprocess.run([*compose, "down", "--volumes", "--remove-orphans"], env=env, check=False)


if __name__ == "__main__":
    main()
