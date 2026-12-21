import json
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from app.routers.web_search_settings import read_defaults
from app.security import BROWSER_HEADER
from app.services.groq import (
    DEFAULT_MODEL as GROQ_DEFAULT_MODEL,
    chat_with_groq,
    stream_chat_with_groq,
)
from app.services.ranking import PRE_RERANK_COUNT, RESULT_COUNT

router = APIRouter()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    web_search_enabled: bool = True
    max_web_pages: int = Field(default=10, ge=1, le=50)
    use_cross_encoder: bool = True
    cache_lookup_enabled: bool = False
    cache_write_enabled: bool = False
    cache_candidate_count: int = Field(default=5, ge=1, le=50)
    pre_rerank_count: int = Field(default=PRE_RERANK_COUNT, ge=1, le=50)
    result_count: int = Field(default=RESULT_COUNT, ge=1, le=50)


def _chat_parameters(request: Request, chat: ChatRequest) -> dict[str, Any]:
    parameters = chat.model_dump()
    parameters["model"] = chat.model or GROQ_DEFAULT_MODEL
    if request.headers.get(BROWSER_HEADER) == "1":
        preferences = read_defaults(request)
        if not preferences.can_edit:
            defaults = preferences.defaults.model_dump(
                exclude={"web_search_enabled", "use_cross_encoder"}
            )
            parameters.update(defaults)
        if request.app.state.browser_sessions.account_id(request) is None:
            parameters.update(cache_lookup_enabled=False, cache_write_enabled=False)
    return parameters


@router.post("/chat/groq")
def groq_chat(chat: ChatRequest, request: Request) -> dict[str, Any]:
    return chat_with_groq(**_chat_parameters(request, chat))


@router.post("/chat/groq/stream")
def groq_chat_stream(chat: ChatRequest, request: Request) -> StreamingResponse:
    parameters = _chat_parameters(request, chat)

    def events():
        try:
            yield from stream_chat_with_groq(**parameters)
        except HTTPException as exc:
            yield {"type": "error", "status": "fail", "detail": exc.detail}

    def encode_events():
        for event in events():
            yield f"{json.dumps(event, ensure_ascii=False)}\n"

    return StreamingResponse(
        encode_events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
