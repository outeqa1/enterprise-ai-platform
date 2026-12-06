"""A local coordinator agent using the A2A SDK to contact a fixed worker."""

import asyncio
import logging
from uuid import uuid4

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.types import Message, Part, Role, SendMessageRequest

logger = logging.getLogger(__name__)
WORKER_URL = "http://127.0.0.1:41241"


async def delegate_count(text: str, token: str, *, transport=None):
    """Delegate once; do not retry submitted tasks because submission may have succeeded."""
    if not text or len(text) > 2000:
        raise ValueError("Text must contain between 1 and 2000 characters")
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}", "A2A-Version": "1.0"}, timeout=40, transport=transport) as http:
        # Retry only card discovery, a read-only request. Never follow an advertised URL to another origin.
        for attempt in range(2):
            try:
                card = await A2ACardResolver(http, WORKER_URL).get_agent_card()
                break
            except (httpx.TimeoutException, httpx.NetworkError):
                logger.warning("A2A card discovery failed attempt=%s", attempt + 1)
        else:
            raise RuntimeError("A2A worker unavailable")
        if any(interface.url != f"{WORKER_URL}/a2a/jsonrpc" or interface.protocol_binding != "JSONRPC"
               for interface in card.supported_interfaces):
            raise ValueError("Unexpected A2A interface")
        config = ClientConfig(streaming=False, httpx_client=http, supported_protocol_bindings=["JSONRPC"])
        client = await create_client(card, client_config=config)
        try:
            request = SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid4()), parts=[Part(text=text)]))
            async with asyncio.timeout(45):
                events = [event async for event in client.send_message(request)]
            logger.info("A2A delegation completed events=%s", len(events))
            return events
        finally:
            await client.close()
