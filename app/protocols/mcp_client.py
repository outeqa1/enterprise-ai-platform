"""Connect to the fixed local MCP subprocess and allow only read-only tools."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from app.observability import instrument_operation

ALLOWED_TOOLS = frozenset({"count_words"})
logger = logging.getLogger(__name__)


@asynccontextmanager
async def local_session():
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.protocols.mcp_server"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


async def discover_local():
    async with asyncio.timeout(15):
        async with local_session() as session:
            tools = await session.list_tools()
            resources = await session.list_resources()
            prompts = await session.list_prompts()
            return {"tools": [tool.name for tool in tools.tools if tool.name in ALLOWED_TOOLS],
                    "resources": [str(resource.uri) for resource in resources.resources],
                    "prompts": [prompt.name for prompt in prompts.prompts]}


async def read_local_examples(text: str):
    async with asyncio.timeout(15):
        async with local_session() as session:
            resource = await session.read_resource("policy://tools")
            prompt = await session.get_prompt("count_instruction", {"text": text})
            return resource, prompt


async def _call_local_tool(name: str, arguments: dict):
    if name not in ALLOWED_TOOLS:
        raise ValueError("Tool is not allowed")
    for attempt in range(2):
        try:
            async with asyncio.timeout(15):
                async with local_session() as session:
                    tools = await session.list_tools()
                    available = name in {tool.name for tool in tools.tools}
                    result = await session.call_tool(name, arguments) if available else None
                if not available:
                    raise ValueError("Allowed tool is unavailable")
                if result.isError:
                    raise ValueError("MCP tool rejected the input")
                return result
        except (TimeoutError, OSError) as exc:
            logger.warning("MCP transport failure attempt=%s error=%s", attempt + 1, type(exc).__name__)
    raise RuntimeError("MCP server unavailable")


@instrument_operation('mcp_tool')
async def call_local_tool(name: str, arguments: dict):
    if sys.platform != "win32":
        return await _call_local_tool(name, arguments)

    # Psycopg requires the main Windows event loop to be Selector; subprocesses
    # require Proactor. Run the MCP transport on a dedicated Proactor thread.
    def run_in_proactor():
        with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop) as runner:
            return runner.run(_call_local_tool(name, arguments))

    return await asyncio.to_thread(run_in_proactor)
