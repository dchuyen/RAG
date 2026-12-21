import sqlite3

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from starlette.concurrency import run_in_threadpool

from app.database import authenticate, register_account
from app.security import SESSION_COOKIE, SESSION_LIFETIME, require_browser_header
from app.services.chat_ui import TEMPLATE_DIR

router = APIRouter(include_in_schema=False)
NO_STORE = {"Cache-Control": "no-store"}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr = Field(min_length=1, max_length=1024)


class RegistrationRequest(LoginRequest):
    password: SecretStr = Field(min_length=6, max_length=1024)
    confirm_password: SecretStr = Field(min_length=6, max_length=1024)

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


@router.get("/")
@router.get("/chat")
def chat_page(request: Request):
    signed_in = request.app.state.browser_sessions.is_active(request)
    page = (TEMPLATE_DIR / "gemini_chat.html").read_text(encoding="utf-8")
    return HTMLResponse(
        page.replace('data-signed-in="false"', f'data-signed-in="{str(signed_in).lower()}"', 1),
        headers=NO_STORE,
    )


@router.get("/login")
async def login_page(request: Request):
    if request.app.state.browser_sessions.is_active(request):
        return RedirectResponse("/", status_code=303, headers=NO_STORE)
    return FileResponse(
        TEMPLATE_DIR / "login.html", media_type="text/html", headers=NO_STORE
    )


@router.get("/register")
async def registration_page(request: Request):
    if request.app.state.browser_sessions.is_active(request):
        return RedirectResponse("/", status_code=303, headers=NO_STORE)
    return FileResponse(
        TEMPLATE_DIR / "register.html", media_type="text/html", headers=NO_STORE
    )


def require_auth_transport(request: Request) -> None:
    require_browser_header(request)
    if (
        request.url.scheme != "https"
        and request.url.hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise HTTPException(status_code=403, detail="Truy cập từ xa yêu cầu HTTPS.")


def start_session(request: Request, account_id: int) -> Response:
    sessions = request.app.state.browser_sessions
    sessions.revoke(request)
    response = Response(status_code=204, headers=NO_STORE)
    response.set_cookie(
        SESSION_COOKIE, sessions.create(account_id), max_age=SESSION_LIFETIME,
        httponly=True, secure=request.url.scheme == "https", samesite="strict",
    )
    return response


@router.post("/register")
async def register(request: Request) -> Response:
    require_auth_transport(request)
    try:
        credentials = RegistrationRequest.model_validate(await request.json())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Nhập tên đăng nhập và mật khẩu có ít nhất 6 ký tự.",
            headers=NO_STORE,
        ) from None

    password = credentials.password.get_secret_value()
    if password != credentials.confirm_password.get_secret_value():
        raise HTTPException(
            status_code=422, detail="Hai mật khẩu không khớp.", headers=NO_STORE
        )
    try:
        account_id = await run_in_threadpool(
            register_account, request.app.state.database_path, credentials.username, password
        )
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409, detail="Không thể dùng tên đăng nhập này.", headers=NO_STORE
        ) from None
    except UnicodeError:
        raise HTTPException(
            status_code=422, detail="Thông tin đăng ký không hợp lệ.", headers=NO_STORE
        ) from None
    return start_session(request, account_id)


@router.post("/login")
async def login(request: Request) -> Response:
    require_auth_transport(request)

    try:
        credentials = LoginRequest.model_validate(await request.json())
    except ValueError:
        raise HTTPException(
            status_code=422, detail="Thông tin đăng nhập không hợp lệ.", headers=NO_STORE
        ) from None

    account_id = await run_in_threadpool(
        authenticate, request.app.state.database_path,
        credentials.username, credentials.password.get_secret_value(),
    )
    if account_id is None:
        raise HTTPException(
            status_code=401,
            detail="Tên đăng nhập hoặc mật khẩu không đúng.",
            headers=NO_STORE,
        )

    return start_session(request, account_id)


@router.post("/logout")
async def logout(request: Request) -> Response:
    require_browser_header(request)
    request.app.state.browser_sessions.revoke(request)
    response = Response(status_code=204, headers=NO_STORE)
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, secure=request.url.scheme == "https", samesite="strict",
    )
    return response
