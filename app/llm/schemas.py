"""Chat contracts for plain, streamed, and structured responses."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


class ChatResponse(BaseModel):
    answer: str


class StructuredResponse(BaseModel):
    answer: str = Field(description="Answer in the language of the user's request")
    uncertainty: str = Field(description="Known uncertainty or limitations")


class ToolResponse(BaseModel):
    answer: str
    tool_used: bool
