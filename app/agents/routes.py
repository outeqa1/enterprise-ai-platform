"""Local agent runs, human approval and explicitly stored memory."""

from typing import Annotated, Literal
import logging
import asyncio
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import Command
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.auth import authenticate
from app.agents.checkpoint import persistent_graph
from app.agents.models import AgentMemory, AgentRun
from app.database import get_session
from app.database import get_engine

router = APIRouter(prefix="/agents", tags=["agents"])
logger = logging.getLogger(__name__)
Session = Annotated[AsyncSession, Depends(get_session)]
Owner = Annotated[str, Depends(authenticate)]
background_runs: set[asyncio.Task] = set()


class RunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    route: Literal["rag", "classification", "tool"] | None = None
    require_approval: bool = True
    memory_namespace: str | None = Field(default=None, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")


class ApprovalRequest(BaseModel):
    approved: bool


class MemoryRequest(BaseModel):
    namespace: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    content: str = Field(min_length=1, max_length=2000)


def result_view(result: dict, thread_id: str) -> dict:
    pending = result.get("__interrupt__") or ()
    if pending:
        return {"thread_id": thread_id, "status": "awaiting_approval", "approval": pending[0].value, "events": result.get("events", [])}
    return {"thread_id": thread_id, "status": result.get("status", "failed"),
            "result": result.get("result"), "sources": result.get("sources", []), "error": result.get("error"), "events": result.get("events", [])}


@router.post("/runs")
async def start_run(body: RunRequest, owner: Owner, session: Session, background: bool = False) -> dict:
    thread_id = str(uuid4())
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 12}
    notes = []
    if body.memory_namespace:
        notes = list((await session.scalars(select(AgentMemory.content).where(
            AgentMemory.owner_id == owner, AgentMemory.namespace == body.memory_namespace
        ).order_by(AgentMemory.created_at.desc()).limit(3))).all())
    state = {"request": body.message, "owner_id": owner, "require_approval": body.require_approval, "steps": 0, "memory_notes": notes}
    if body.route is not None:
        state["route"] = body.route
    try:
        session.add(AgentRun(id=UUID(thread_id), owner_id=owner, status="starting"))
        await session.commit()
        if background:
            async def execute_background() -> None:
                factory = async_sessionmaker(get_engine(), expire_on_commit=False)
                try:
                    async with persistent_graph() as graph:
                        view = result_view(await graph.ainvoke(state, config), thread_id)
                    status = view['status']
                except Exception as exc:
                    logger.error('Background agent failed: %s', type(exc).__name__)
                    status = 'failed'
                async with factory() as db:
                    saved = await db.get(AgentRun, UUID(thread_id))
                    if saved is not None:
                        saved.status = status
                        await db.commit()
            task = asyncio.create_task(execute_background())
            background_runs.add(task)
            task.add_done_callback(background_runs.discard)
            return {'thread_id': thread_id, 'status': 'starting', 'events': []}
        async with persistent_graph() as graph:
            view = result_view(await graph.ainvoke(state, config), thread_id)
        run = await session.get(AgentRun, UUID(thread_id))
        run.status = view["status"]
        await session.commit()
        return view
    except Exception as exc:
        logger.error("Agent start failed: %s", type(exc).__name__)
        try:
            run = await session.get(AgentRun, UUID(thread_id))
            if run is not None:
                run.status = "failed"
                await session.commit()
        except Exception:
            await session.rollback()
        raise HTTPException(status_code=500, detail="Agent workflow failed") from exc


@router.post("/runs/{thread_id}/resume")
async def resume(thread_id: UUID, body: ApprovalRequest, owner: Owner, session: Session) -> dict:
    config = {"configurable": {"thread_id": str(thread_id)}, "recursion_limit": 12}
    run = await session.scalar(select(AgentRun).where(AgentRun.id == thread_id, AgentRun.owner_id == owner))
    if run is None:
        raise HTTPException(status_code=404, detail="No pending approval for this run")
    locked = await session.scalar(text("SELECT pg_try_advisory_xact_lock(hashtextextended(:thread_id, 0))"), {"thread_id": str(thread_id)})
    if not locked:
        raise HTTPException(status_code=409, detail="Run is already being resumed")
    try:
        async with persistent_graph() as graph:
            snapshot = await graph.aget_state(config)
            if not snapshot.next or snapshot.next != ("approval",):
                raise HTTPException(status_code=404, detail="No pending approval for this run")
            view = result_view(await graph.ainvoke(Command(resume=body.approved), config), str(thread_id))
        run.status = view["status"]
        await session.commit()
        return view
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Agent resume failed: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Agent workflow failed") from exc


@router.get("/runs/{thread_id}")
async def get_run(thread_id: UUID, owner: Owner, session: Session) -> dict:
    run = await session.scalar(select(AgentRun).where(AgentRun.id == thread_id, AgentRun.owner_id == owner))
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    run_status = run.status
    # Checkpointer setup may create indexes concurrently and must not wait on
    # this request's open read transaction.
    await session.rollback()
    async with persistent_graph() as graph:
        snapshot = await graph.aget_state({"configurable": {"thread_id": str(thread_id)}})
    if snapshot.next == ("approval",):
        pending = next((item for task in snapshot.tasks for item in task.interrupts), None)
        if pending:
            return {"thread_id": str(thread_id), "status": "awaiting_approval", "approval": pending.value, "events": snapshot.values.get("events", [])}
    return result_view(snapshot.values, str(thread_id)) if snapshot.values.get("status") else {"thread_id": str(thread_id), "status": run_status, "events": snapshot.values.get('events', [])}


@router.post("/memories", status_code=201)
async def save_memory(body: MemoryRequest, session: Session, owner: Owner) -> dict:
    entry = AgentMemory(namespace=body.namespace, content=body.content, owner_id=owner)
    session.add(entry)
    await session.commit()
    return {"id": entry.id, "namespace": entry.namespace, "content": entry.content}


@router.get("/memories/{namespace}")
async def list_memories(namespace: str, session: Session, owner: Owner) -> dict:
    if not namespace or len(namespace) > 64 or not namespace.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid namespace")
    entries = (await session.scalars(select(AgentMemory).where(AgentMemory.namespace == namespace, AgentMemory.owner_id == owner)
                                     .order_by(AgentMemory.created_at.desc()).limit(20))).all()
    return {"items": [{"id": item.id, "content": item.content} for item in entries]}
