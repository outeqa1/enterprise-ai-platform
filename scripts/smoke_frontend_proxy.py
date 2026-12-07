"""Check the Vite proxy against an isolated authenticated local API process."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx


def main() -> None:
    for port in (8000, 5173):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is not available")
    owner = "ui_" + uuid4().hex
    token = secrets.token_hex(32)
    environment = os.environ.copy()
    environment["AGENT_USERS_JSON"] = json.dumps({owner: token})
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    backend = subprocess.Popen([sys.executable, "-m", "app.server"], env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    frontend = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "5173", "--strictPort"], cwd="frontend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    document_id = None
    try:
        with httpx.Client(base_url="http://127.0.0.1:5173", timeout=2, headers={"Authorization": f"Bearer {token}"}) as client:
            for _ in range(60):
                try:
                    if client.get("/api/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                if backend.poll() is not None or frontend.poll() is not None:
                    raise RuntimeError("Development server failed to start")
                time.sleep(0.5)
            else:
                raise RuntimeError("Development server startup timed out")
            created = client.post("/api/documents", json={"title": "Synthetic UI test", "content": "Test document"})
            created.raise_for_status()
            document_id = created.json()["id"]
            response = client.get("/api/documents")
            response.raise_for_status()
            assert any(item["id"] == document_id for item in response.json())
            deleted = client.delete(f"/api/documents/{document_id}")
            deleted.raise_for_status()
            document_id = None
            print("Authenticated document CRUD through the Vite proxy passed")
    finally:
        if document_id is not None:
            try:
                httpx.delete(f"http://127.0.0.1:8000/documents/{document_id}", headers={"Authorization": f"Bearer {token}"}, timeout=5)
            except httpx.HTTPError:
                pass
        for process in (frontend, backend):
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
