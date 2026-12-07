"""Separate tagged model reasoning from visible answers, including split tags."""
import re
from collections.abc import AsyncIterator

MAX_RESPONSE = 1_000_000


def visible_answer(value: str) -> str:
    # An orphan closing tag means preceding text may be untagged reasoning.
    closes = list(re.finditer(r'</think\s*>', value, flags=re.IGNORECASE))
    if closes:
        value = value[closes[-1].end():]
    opening = re.search(r'<think\s*>', value, flags=re.IGNORECASE)
    if opening:
        value = value[:opening.start()]
    return re.sub(r'</?think\s*>', '', value, flags=re.IGNORECASE).strip()


async def final_answer_stream(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    # Buffer the complete answer: a closing tag can arrive in any later chunk.
    parts: list[str] = []
    size = 0
    async for chunk in chunks:
        size += len(chunk)
        if size > MAX_RESPONSE:
            raise ValueError('Model response exceeds the maximum size')
        parts.append(chunk)
    answer = visible_answer(''.join(parts))
    if not answer:
        raise ValueError('Model returned no visible answer')
    yield answer
