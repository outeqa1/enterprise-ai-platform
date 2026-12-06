"""Exercise local Qwen3 agent routing and resume in English and Russian."""

import asyncio
import json
import os
import sys
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.checkpoint import persistent_graph
from app.agents.models import AgentRun
from app.config import get_settings
from app.main import app


async def cleanup(ids: list[str]) -> None:
    async with persistent_graph() as graph:
        for item in ids:
            await graph.checkpointer.adelete_thread(item)
    engine = create_async_engine(get_settings().database_url)
    async with async_sessionmaker(engine)() as session:
        await session.execute(delete(AgentRun).where(AgentRun.id.in_([UUID(item) for item in ids])))
        await session.commit()
    await engine.dispose()


def main() -> None:
    owner = f"smoke_{uuid4().hex}"
    token = uuid4().hex + uuid4().hex
    os.environ["AGENT_USERS_JSON"] = json.dumps({owner: token})
    get_settings.cache_clear()
    ids = []
    try:
        with TestClient(app) as client:
            for message in ("Classify this document: the invoice is ready for payment.",
                            "Классифицируй документ: сотрудник подал заявление на отпуск."):
                headers = {"Authorization": f"Bearer {token}"}
                started = client.post("/agents/runs", headers=headers, json={"message": message})
                started.raise_for_status()
                data = started.json()
                ids.append(data["thread_id"])
                if data["status"] != "awaiting_approval":
                    raise RuntimeError(f"Expected approval, got {data['status']}")
                resumed = client.post(f"/agents/runs/{data['thread_id']}/resume", headers=headers, json={"approved": True})
                resumed.raise_for_status()
                print(json.dumps({"input": message, "route": data["approval"]["route"], "result": resumed.json()}, ensure_ascii=False))
                if resumed.json()["status"] != "completed":
                    raise RuntimeError("Agent did not complete")
    finally:
        if ids:
            asyncio.run(cleanup(ids))


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    main()
