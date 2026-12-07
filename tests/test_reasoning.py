"""Regression tests for reasoning tags split across model chunks."""
import pytest
from app.llm.reasoning import final_answer_stream, visible_answer


@pytest.mark.parametrize(('text', 'expected'), [
    ('<think>private analysis</think>Final answer', 'Final answer'),
    ('private analysis</think>Ответ', 'Ответ'),
    ('<THINK>private</THINK>Answer', 'Answer'),
    ('Answer<think>unfinished', 'Answer'),
    ('Normal answer', 'Normal answer'),
])
def test_visible_answer(text, expected):
    assert visible_answer(text) == expected


@pytest.mark.anyio
async def test_tags_split_at_every_character():
    async def chunks():
        for char in '<think>private reasoning</think>Visible answer':
            yield char
    assert ''.join([part async for part in final_answer_stream(chunks())]) == 'Visible answer'


@pytest.fixture
def anyio_backend():
    return 'asyncio'
