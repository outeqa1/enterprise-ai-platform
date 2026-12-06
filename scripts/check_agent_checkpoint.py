"""Check if an agent checkpoint has a pending approval in a fresh process."""

import asyncio
import sys

from app.agents.checkpoint import persistent_graph


async def main(thread_id: str) -> None:
    async with persistent_graph() as graph:
        snapshot = await graph.aget_state({"configurable": {"thread_id": thread_id}})
        print("pending" if snapshot.next == ("approval",) else "not-pending")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main(sys.argv[1]))
