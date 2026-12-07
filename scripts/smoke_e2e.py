"""Run browser tests against temporary local frontend and API processes."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings


async def cleanup(owner: str, collection: str) -> None:
    engine = create_async_engine(get_settings().database_url)
    chunks_exist = False
    try:
        async with engine.begin() as connection:
            chunks_exist = bool(await connection.scalar(text("SELECT EXISTS (SELECT 1 FROM document_chunks c JOIN documents d ON c.document_id = d.id WHERE d.owner_id = :owner)"), {"owner": owner}))
            await connection.execute(text("DELETE FROM documents WHERE owner_id = :owner"), {"owner": owner})
            await connection.execute(text("DELETE FROM conversations WHERE owner_id = :owner"), {"owner": owner})
            runs = (await connection.execute(text("SELECT id FROM agent_runs WHERE owner_id = :owner"), {"owner": owner})).scalars().all()
            for run in runs:
                for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
                    await connection.execute(text(f"DELETE FROM {table} WHERE thread_id = :thread_id"), {"thread_id": str(run)})
            await connection.execute(text("DELETE FROM agent_runs WHERE owner_id = :owner"), {"owner": owner})
    finally:
        await engine.dispose()
    if not collection.startswith("e2e_"):
        raise ValueError("Refusing to delete a non-test collection")
    if not chunks_exist:
        return
    qdrant = AsyncQdrantClient(url=get_settings().qdrant_url)
    try:
        if await qdrant.collection_exists(collection):
            await qdrant.delete_collection(collection)
    finally:
        await qdrant.close()


def main() -> None:
    for port in (8000, 5173):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js is required")
    token = secrets.token_hex(32)
    owner = "e2e_" + uuid4().hex
    collection = "e2e_" + uuid4().hex
    environment = os.environ.copy()
    environment["AGENT_USERS_JSON"] = json.dumps({owner: token})
    environment["E2E_USER_TOKEN"] = token
    environment["QDRANT_COLLECTION"] = collection
    chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if sys.platform == "win32" and chrome.is_file():
        environment["E2E_CHROME_PATH"] = str(chrome)
    screenshot = Path("docs/screenshots/workspace.png")
    screenshot.parent.mkdir(parents=True, exist_ok=True)
    environment["E2E_SCREENSHOT"] = str(screenshot.resolve())
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    backend = subprocess.Popen([sys.executable, "-m", "app.server"], env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    frontend = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "5173", "--strictPort"], cwd="frontend", env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    try:
        with httpx.Client(timeout=2) as client:
            for _ in range(60):
                try:
                    if client.get("http://127.0.0.1:5173/api/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                if frontend.poll() is not None or backend.poll() is not None:
                    raise RuntimeError("A development server failed to start")
                time.sleep(0.5)
            else:
                raise RuntimeError("Development server startup timed out")
        command = ["cmd.exe", "/d", "/c", "npm.cmd", "run", "test:e2e"] if sys.platform == "win32" else ["npm", "run", "test:e2e"]
        subprocess.run(command, cwd="frontend", env=environment, check=True)
    finally:
        for process in (frontend, backend):
            process.terminate()
            process.wait(timeout=10)
        asyncio.run(cleanup(owner, collection))


if __name__ == "__main__":
    main()
