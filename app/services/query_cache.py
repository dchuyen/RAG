import asyncio
import hashlib
import json
import math
import os
import time
from functools import lru_cache
from time import perf_counter
from typing import Any

import chromadb
from fastapi import HTTPException

from app.services.chroma import CHROMA_DB_PATH
from app.services.embeddings import DEFAULT_MODEL, encode_texts
from app.services.ranking import _cross_encoder_scores

CHROMA_QUERY_CACHE_COLLECTION_NAME = os.getenv(
    "CHROMA_QUERY_CACHE_COLLECTION_NAME",
    "semantic_query_cache",
)
CACHE_TTL_SECONDS = 5 * 60
CACHE_CLEANUP_INTERVAL_SECONDS = 30
QUERY_CACHE_LOOKUP_ENABLED = True
QUERY_CACHE_WRITE_ENABLED = True


@lru_cache(maxsize=1)
def _get_query_cache_collection() -> Any:
    client = chromadb.PersistentClient(path=str(CHROMA_DB_PATH))
    return client.get_or_create_collection(
        name=CHROMA_QUERY_CACHE_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )


def store_query_cache(
    query: str,
    response: dict[str, Any],
    model: str = DEFAULT_MODEL,
    enabled: bool = False,
) -> None:
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(status_code=422, detail="Truy vấn cache không được để trống.")
    if not enabled or not QUERY_CACHE_WRITE_ENABLED:
        return

    query_embedding = encode_texts(
        [cleaned_query],
        model,
        normalize=True,
        text_type="query",
    )[0]
    cache_id = hashlib.sha256(
        f"{model}\0{cleaned_query}".encode("utf-8")
    ).hexdigest()
    payload = json.dumps(
        response,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    _get_query_cache_collection().upsert(
        ids=[cache_id],
        documents=[payload],
        metadatas=[
            {
                "model": model,
                "query": cleaned_query,
                "expires_at": time.time() + CACHE_TTL_SECONDS,
            }
        ],
        embeddings=[query_embedding],
    )


def query_query_cache(
    query: str,
    n_results: int = 5,
    model: str = DEFAULT_MODEL,
    enabled: bool = False,
) -> dict[str, Any] | None:
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(status_code=422, detail="Nội dung tìm kiếm không được để trống.")
    if isinstance(n_results, bool) or not isinstance(n_results, int) or n_results < 1:
        raise HTTPException(status_code=422, detail="n_results phải lớn hơn 0.")
    if not enabled or not QUERY_CACHE_LOOKUP_ENABLED:
        return None

    cosine_started = perf_counter()
    collection = _get_query_cache_collection()
    where = {
        "$and": [
            {"model": model},
            {"expires_at": {"$gt": time.time()}},
        ]
    }
    vector_count = collection.count()
    if not vector_count:
        return None

    query_embedding = encode_texts(
        [cleaned_query],
        model,
        normalize=True,
        text_type="query",
    )[0]
    records = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(n_results, vector_count),
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    candidates: list[tuple[str, dict[str, Any], float]] = []
    for payload, metadata, distance in zip(
        records["documents"][0],
        records["metadatas"][0],
        records["distances"][0],
    ):
        if not isinstance(payload, str):
            continue
        try:
            cached_response = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if not isinstance(cached_response, dict):
            continue

        cached_query = metadata.get("query") if isinstance(metadata, dict) else None
        if not isinstance(cached_query, str) or not cached_query.strip():
            cached_query = cached_response.get("query")
        if isinstance(cached_query, str) and cached_query.strip():
            candidates.append((cached_query, cached_response, 1 - distance))

    cosine_seconds = perf_counter() - cosine_started
    if not candidates:
        return None

    cross_encoder_started = perf_counter()
    scores = _cross_encoder_scores(
        cleaned_query,
        [{"text": cached_query} for cached_query, _, _ in candidates],
    )
    cross_encoder_seconds = perf_counter() - cross_encoder_started
    best_index = max(range(len(scores)), key=scores.__getitem__)
    compared_candidates = []
    for index, ((cached_query, _, cosine_score), cross_encoder_score) in enumerate(
        zip(candidates, scores)
    ):
        compared_candidates.append(
            {
                "query": cached_query,
                "cosine_score": cosine_score,
                "cross_encoder_score": cross_encoder_score,
                "selected": index == best_index,
            }
        )
    compared_candidates.sort(
        key=lambda candidate: candidate["cross_encoder_score"],
        reverse=True,
    )
    cross_encoder_score = scores[best_index]
    if cross_encoder_score >= 0:
        relevance_score = 1 / (1 + math.exp(-cross_encoder_score))
    else:
        exponential_score = math.exp(cross_encoder_score)
        relevance_score = exponential_score / (1 + exponential_score)

    return {
        "cached_response": candidates[best_index][1],
        "relevance_score": relevance_score,
        "cosine_score": candidates[best_index][2],
        "candidates": compared_candidates,
        "step_timings": {
            "cache_cosine_seconds": cosine_seconds,
            "cache_cross_encoder_seconds": cross_encoder_seconds,
        },
    }


def cleanup_expired_query_cache() -> int:
    collection = _get_query_cache_collection()
    records = collection.get(include=["metadatas"])
    now = time.time()
    expired_ids = [
        cache_id
        for cache_id, metadata in zip(records["ids"], records["metadatas"])
        if not metadata
        or not isinstance(metadata.get("expires_at"), (int, float))
        or metadata["expires_at"] <= now
    ]
    if expired_ids:
        collection.delete(ids=expired_ids)
    return len(expired_ids)


async def run_query_cache_cleanup() -> None:
    while True:
        await asyncio.to_thread(cleanup_expired_query_cache)
        await asyncio.sleep(CACHE_CLEANUP_INTERVAL_SECONDS)
