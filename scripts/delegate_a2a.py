"""A coordinator process delegating a text to the local A2A worker."""

import argparse
import asyncio
import os

from a2a.types import TaskState

from app.protocols.a2a_client import delegate_count


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("text")
    args = parser.parse_args()
    token = os.environ.get("A2A_USER_TOKEN")
    if not token:
        raise SystemExit("Set A2A_USER_TOKEN in the private process environment")
    events = await delegate_count(args.text, token)
    task = events[-1].task
    print(f"task_id={task.id} status={TaskState.Name(task.status.state)}")
    if task.artifacts:
        print(f"word_count={task.artifacts[0].parts[0].text}")


if __name__ == "__main__":
    asyncio.run(main())
