import os
import re
from secrets import compare_digest, token_urlsafe
from time import monotonic
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(auto_error=False)


def load_access_token() -> bytes:
    load_dotenv()
    token = os.getenv("RAG_ACCESS_TOKEN", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,}", token):
        raise RuntimeError(
            "Configure RAG_ACCESS_TOKEN with a URL-safe token of at least 43 characters."
        )
    return token.encode("ascii")


async def require_access_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> None:
    if credentials and compare_digest(
        credentials.credentials.encode("utf-8"), request.app.state.access_token
    ):
        return

    if (
        request.headers.get(BROWSER_HEADER) == "1"
        and request.app.state.browser_sessions.is_active(request)
    ):
        return

    raise HTTPException(
        status_code=401,
        detail="Cần đăng nhập hoặc cung cấp khóa truy cập hợp lệ.",
        headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
    )


SESSION_COOKIE = "rag_session"
SESSION_LIFETIME = 8 * 60 * 60
BROWSER_HEADER = "X-RAG-Browser"
MAX_SESSIONS = 128


async def allow_guest_chat(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> None:
    if request.headers.get(BROWSER_HEADER) != "1":
        await require_access_token(request, credentials)


class BrowserSessions:
    def __init__(self) -> None:
        self.sessions: dict[str, tuple[int, float]] = {}

    def create(self, account_id: int) -> str:
        now = monotonic()
        self.sessions = {
            token: session for token, session in self.sessions.items() if session[1] > now
        }
        if len(self.sessions) >= MAX_SESSIONS:
            del self.sessions[next(iter(self.sessions))]
        token = token_urlsafe(32)
        self.sessions[token] = (account_id, now + SESSION_LIFETIME)
        return token

    def is_active(self, request: Request) -> bool:
        return self.account_id(request) is not None

    def account_id(self, request: Request) -> int | None:
        session = self.sessions.get(request.cookies.get(SESSION_COOKIE, ""))
        if session and session[1] > monotonic():
            return session[0]
        return None

    def revoke(self, request: Request) -> None:
        self.sessions.pop(request.cookies.get(SESSION_COOKIE, ""), None)


def require_browser_header(request: Request) -> None:
    if request.headers.get(BROWSER_HEADER) != "1":
        raise HTTPException(status_code=403, detail="Yêu cầu không hợp lệ.")


def require_account(request: Request) -> int:
    require_browser_header(request)
    account_id = request.app.state.browser_sessions.account_id(request)
    if account_id is None:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập.")
    return account_id


BrowserAccount = Annotated[int, Depends(require_account)]
