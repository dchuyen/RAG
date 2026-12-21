from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool

from app.database import connect
from app.security import BrowserAccount, require_browser_header

router = APIRouter(prefix="/api/web-search-defaults", include_in_schema=False)
SearchCount = Annotated[int, Field(strict=True, ge=1, le=50)]


class WebSearchDefaults(BaseModel):
    web_search_enabled: StrictBool
    max_web_pages: SearchCount
    pre_rerank_count: SearchCount
    result_count: SearchCount
    use_cross_encoder: StrictBool
    cache_lookup_enabled: StrictBool
    cache_candidate_count: SearchCount
    cache_write_enabled: StrictBool


INITIAL_DEFAULTS = WebSearchDefaults(
    web_search_enabled=True,
    max_web_pages=5,
    pre_rerank_count=5,
    result_count=3,
    use_cross_encoder=True,
    cache_lookup_enabled=False,
    cache_candidate_count=5,
    cache_write_enabled=False,
)


class WebSearchPreferences(BaseModel):
    defaults: WebSearchDefaults
    can_edit: bool


def is_admin(database, account_id: int) -> bool:
    return database.execute(
        "SELECT 1 FROM admin_accounts WHERE account_id = ?", (account_id,)
    ).fetchone() is not None


@router.get("")
def read_defaults(request: Request) -> WebSearchPreferences:
    require_browser_header(request)
    account_id = request.app.state.browser_sessions.account_id(request)
    with connect(request.app.state.database_path) as database:
        row = database.execute("SELECT settings FROM web_search_defaults WHERE id = 1").fetchone()
        return WebSearchPreferences(
            defaults=WebSearchDefaults.model_validate_json(row["settings"]) if row else INITIAL_DEFAULTS,
            can_edit=account_id is not None and is_admin(database, account_id),
        )


@router.put("")
def update_defaults(
    request: Request, account_id: BrowserAccount, settings: WebSearchDefaults
) -> WebSearchPreferences:
    with connect(request.app.state.database_path) as database:
        if not is_admin(database, account_id):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được sửa mặc định chung.")
        database.execute("""
            INSERT INTO web_search_defaults (id, settings) VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET settings = excluded.settings
        """, (settings.model_dump_json(),))
    return WebSearchPreferences(defaults=settings, can_edit=True)
