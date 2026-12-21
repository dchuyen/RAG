import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.database import initialize_database
from app.routers import chat, chat_ui, conversations, embeddings, semantic_search, web_search_settings
from app.security import BrowserSessions, SESSION_COOKIE, allow_guest_chat, load_access_token, require_access_token
from app.services.query_cache import run_query_cache_cleanup

logger = logging.getLogger(__name__)


def _log_cache_cleanup_failure(task: asyncio.Task[None]) -> None:
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        logger.error(
            "Tác vụ dọn cache đã dừng do lỗi.",
            exc_info=(type(error), error, error.__traceback__),
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.access_token = load_access_token()
    app.state.browser_sessions = BrowserSessions()
    app.state.database_path = initialize_database(sync_admin_password=True)

    from app.services.ranking import preload_cross_encoder
    from app.services.embeddings import preload_embedding_model

    logger.info("Đang nạp trước mô hình cross-encoder và embedding...")
    preload_cross_encoder()
    preload_embedding_model()
    logger.info("Đã nạp xong các mô hình AI khi khởi động server.")

    cache_cleanup_task = asyncio.create_task(run_query_cache_cleanup())
    cache_cleanup_task.add_done_callback(_log_cache_cleanup_failure)
    try:
        yield
    finally:
        cache_cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cache_cleanup_task


app = FastAPI(
    title="RAG API",
    description="API service built with FastAPI.",
    version="0.1.0",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if "authorization" in request.headers or SESSION_COOKIE in request.cookies:
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(chat_ui.router)
app.include_router(conversations.router)
app.include_router(web_search_settings.router)
app.include_router(chat.router, dependencies=[Depends(allow_guest_chat)])
for router in (embeddings.router, semantic_search.router):
    app.include_router(router, dependencies=[Depends(require_access_token)])
