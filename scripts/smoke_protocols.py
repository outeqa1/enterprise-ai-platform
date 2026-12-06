"""Run a local worker process and exercise A2A and MCP using ephemeral credentials."""

import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys

import httpx

from app.protocols.a2a_client import delegate_count
from app.agents.graph import build_graph


async def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 41241))
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["AGENT_USERS_JSON"] = json.dumps({"smoke": token})
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.protocols.a2a_server:app", "--host", "127.0.0.1", "--port", "41241"],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    try:
        async with httpx.AsyncClient(timeout=1) as client:
            for _ in range(60):
                try:
                    response = await client.get("http://127.0.0.1:41241/.well-known/agent-card.json", headers={"Authorization": f"Bearer {token}"})
                    if response.status_code == 200:
                        break
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    pass
                if process.poll() is not None:
                    raise RuntimeError("Worker failed to start")
                await asyncio.sleep(0.5)
            else:
                raise RuntimeError("Worker startup timed out")
        graph = build_graph()
        for language, value in (("English", "A local document"), ("Russian", "Локальный учебный документ")):
            events = await delegate_count(value, token)
            task = events[-1].task
            assert task.artifacts[0].parts[0].text == "3"
            result = await graph.ainvoke({"request": value, "owner_id": "smoke", "route": "tool", "require_approval": False, "steps": 0},
                                         {"configurable": {"thread_id": language}})
            assert result["result"] == "3" and result["status"] == "completed", result
            print(f"{language}: A2A and LangGraph MCP word count = 3")
    finally:
        process.terminate()
        await asyncio.to_thread(process.wait, timeout=10)


if __name__ == "__main__":
    asyncio.run(main())
