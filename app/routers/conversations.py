import json
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.database import connect
from app.security import BrowserAccount

router = APIRouter(prefix="/api/conversations", include_in_schema=False)


ConversationID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


class Message(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    role: Literal["user", "assistant"]
    content: str


class ConversationData(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    messages: list[Message] = Field(min_length=1)


class ConversationUpdate(ConversationData):
    version: int = Field(ge=0)


class LegacyConversation(ConversationData):
    id: ConversationID
    createdAt: datetime
    updatedAt: datetime


def iso_date(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def serialize(row) -> dict:
    return {
        "id": row["id"], "title": row["title"], "version": row["version"],
        "createdAt": row["created_at"], "updatedAt": row["updated_at"],
        "messages": json.loads(row["messages"]),
    }


def pack_messages(conversation: ConversationData) -> str:
    return json.dumps([message.model_dump() for message in conversation.messages], ensure_ascii=False)


INSERT_CONVERSATION = """
    INSERT INTO conversations (account_id, id, title, created_at, updated_at, messages)
    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(account_id, id) DO NOTHING
"""


@router.get("")
def list_conversations(request: Request, account_id: BrowserAccount) -> list[dict]:
    with connect(request.app.state.database_path) as database:
        return [
            serialize(row) for row in database.execute(
                "SELECT * FROM conversations WHERE account_id = ? ORDER BY updated_at DESC",
                (account_id,),
            )
        ]


@router.post("/import", status_code=204)
def import_conversations(
    request: Request, account_id: BrowserAccount, conversations: list[LegacyConversation]
) -> Response:
    with connect(request.app.state.database_path) as database:
        database.executemany(INSERT_CONVERSATION, [
            (account_id, item.id, item.title, iso_date(item.createdAt),
             iso_date(item.updatedAt), pack_messages(item))
            for item in conversations
        ])
    return Response(status_code=204)


@router.put("/{conversation_id}")
def save_conversation(
    request: Request, account_id: BrowserAccount, conversation_id: ConversationID, item: ConversationUpdate
) -> dict:
    now = iso_date(datetime.now(timezone.utc))
    messages = pack_messages(item)
    with connect(request.app.state.database_path) as database:
        if item.version == 0:
            result = database.execute(
                INSERT_CONVERSATION, (account_id, conversation_id, item.title, now, now, messages)
            )
        else:
            result = database.execute("""
                UPDATE conversations SET title = ?, updated_at = ?, messages = ?, version = version + 1
                WHERE account_id = ? AND id = ? AND version = ?
            """, (item.title, now, messages, account_id, conversation_id, item.version))
        if result.rowcount != 1:
            raise HTTPException(status_code=409, detail="Hội thoại đã thay đổi. Hãy tải lại trang.")
        row = database.execute(
            "SELECT * FROM conversations WHERE account_id = ? AND id = ?",
            (account_id, conversation_id),
        ).fetchone()
        return serialize(row)


@router.delete("", status_code=204)
def delete_all_conversations(request: Request, account_id: BrowserAccount) -> Response:
    with connect(request.app.state.database_path) as database:
        database.execute("DELETE FROM conversations WHERE account_id = ?", (account_id,))
    return Response(status_code=204)


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    request: Request, account_id: BrowserAccount, conversation_id: ConversationID, version: int
) -> Response:
    with connect(request.app.state.database_path) as database:
        result = database.execute(
            "DELETE FROM conversations WHERE account_id = ? AND id = ? AND version = ?",
            (account_id, conversation_id, version),
        )
        if not result.rowcount and database.execute(
            "SELECT 1 FROM conversations WHERE account_id = ? AND id = ?",
            (account_id, conversation_id),
        ).fetchone():
            raise HTTPException(status_code=409, detail="Hội thoại đã thay đổi. Hãy tải lại trang.")
    return Response(status_code=204)
