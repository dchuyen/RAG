import os
from pathlib import Path

from dotenv import load_dotenv


def api_auth_headers() -> dict[str, str]:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    token = os.getenv("RAG_ACCESS_TOKEN", "")
    return {"Authorization": f"Bearer {token}"} if token else {}
