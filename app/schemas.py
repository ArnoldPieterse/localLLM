from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    session_id: str = "default"
    messages: list[ChatMessage] = Field(default_factory=list)
    include_history: bool = True
    reset_session: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    used_messages: int
    model: str


class AutoDownloadResponse(BaseModel):
    repo_id: str
    filename: str
    local_path: str
    loaded: bool


class LoadModelRequest(BaseModel):
    repo_id: str
    filename: str
    local_path: str | None = None
