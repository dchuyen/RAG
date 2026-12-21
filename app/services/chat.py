import json
from datetime import datetime
from itertools import chain
from time import perf_counter
from typing import Any, Callable, Iterator

from fastapi import HTTPException
from partial_json_parser import OBJ, STR, MalformedJSON, PartialJSON
from partial_json_parser import loads as load_partial_json

from app.services.markdown_export import render_documents_as_markdown
from app.services.ranking import PRE_RERANK_COUNT, RESULT_COUNT
from app.services.semantic_search import semantic_search
from app.services.system_rule import FINAL_ANSWER_RULE, SYSTEM_RULE


def _parse_search_request(content: str, provider_name: str) -> list[str] | None:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        try:
            partial = load_partial_json(content, OBJ | STR)
        except (MalformedJSON, PartialJSON, json.JSONDecodeError):
            return None
        if isinstance(partial, dict) and partial.get("action") == "search":
            raise HTTPException(
                status_code=502,
                detail=f"{provider_name} API returned an incomplete search request.",
            ) from exc
        return None

    if not isinstance(payload, dict) or payload.get("action") != "search":
        return None
    queries = payload.get("queries", payload.get("query"))
    if isinstance(queries, str):
        queries = [queries]
    if not isinstance(queries, list) or not queries or any(
        not isinstance(query, str) or not query.strip() for query in queries
    ):
        raise HTTPException(
            status_code=502,
            detail=f"{provider_name} API returned invalid search queries.",
        )
    return list(dict.fromkeys(query.strip() for query in queries))


def _read_response_start(
    fragments: Iterator[str], provider_name: str,
) -> tuple[Iterator[str], list[str] | None, str | None]:
    prefix = []
    for fragment in fragments:
        prefix.append(fragment)
        first_text = fragment.lstrip()
        if not first_text:
            continue
        if not first_text.startswith("{"):
            return chain(prefix, fragments), None, None
        # A search request must be complete and validated before it can trigger RAG.
        prefix.extend(fragments)
        content = "".join(prefix)
        queries = _parse_search_request(content, provider_name)
        return iter(prefix), queries, content if queries else None
    return iter(prefix), None, None


def _chat_context(web_search_enabled: bool) -> str:
    search_policy = (
        "Tìm kiếm web đã được BẬT."
        if web_search_enabled
        else "Tìm kiếm web đã bị TẮT cho lượt này. Không được chọn hành động search."
    )
    return (
        f"{search_policy}\n"
        "Thời gian hiện tại theo múi giờ máy chủ là "
        f"{datetime.now().astimezone().isoformat(timespec='seconds')}."
    )


def _format_search_results(search_response: dict[str, Any], top_k: int = 5) -> str:
    results = search_response.get("results", [])
    if not results:
        return "Không tìm thấy tài liệu phù hợp. Hãy nói rõ là chưa tìm thấy nguồn để xác nhận."

    sorted_results = sorted(results, key=lambda result: result["relevance_score"], reverse=True)
    return render_documents_as_markdown(sorted_results[:top_k])


def _run_search_queries(
    queries: list[str],
    max_web_pages: int,
    use_cross_encoder: bool,
    cache_lookup_enabled: bool,
    cache_write_enabled: bool,
    cache_candidate_count: int,
    pre_rerank_count: int,
    result_count: int,
) -> tuple[dict[str, Any], str]:
    responses = [
        (
            query,
            semantic_search(
                query=query,
                max_results=max_web_pages,
                use_cross_encoder=use_cross_encoder,
                cache_lookup_enabled=cache_lookup_enabled,
                cache_write_enabled=cache_write_enabled,
                cache_candidate_count=cache_candidate_count,
                pre_rerank_count=pre_rerank_count,
                result_count=result_count,
            ),
        )
        for query in queries
    ]

    combined_results = []
    combined_timings: dict[str, float] = {}
    failed_pages = []
    total_chunks = 0
    searched_url_count = 0
    scraped_page_count = 0
    formatted_sections = []
    for query, response in responses:
        results = response.get("results", [])
        combined_results.extend(results[:result_count])
        total_chunks += response.get("total_chunks", 0)
        searched_url_count += response.get("searched_url_count", 0)
        scraped_page_count += response.get("scraped_page_count", 0)
        failed_pages.extend(response.get("failed_pages", []))
        for timing, seconds in response.get("step_timings", {}).items():
            combined_timings[timing] = combined_timings.get(timing, 0.0) + seconds
        formatted_sections.append(
            f"### Truy vấn: {query}\n"
            f"{_format_search_results(response, top_k=result_count)}"
        )

    combined_response = {
        "results": combined_results,
        "total_chunks": total_chunks,
        "searched_url_count": searched_url_count,
        "scraped_page_count": scraped_page_count,
        "failed_pages": failed_pages,
        "step_timings": combined_timings,
        "cache_hit": (
            responses[0][1].get("cache_hit", False)
            if len(responses) == 1
            else None
        ),
        "cache_cosine_score": (
            responses[0][1].get("cache_cosine_score")
            if len(responses) == 1
            else None
        ),
        "cached_query": (
            responses[0][1].get("cached_query")
            if len(responses) == 1
            else None
        ),
    }
    return combined_response, "\n\n".join(formatted_sections)


def chat_with_provider(
    provider_name: str,
    api_key: str,
    messages: list[dict[str, str]],
    model: str,
    temperature: float,
    max_tokens: int | None,
    generate_response: Callable[..., dict[str, Any]],
    web_search_enabled: bool = True,
    max_web_pages: int = 10,
    use_cross_encoder: bool = True,
    cache_lookup_enabled: bool = False,
    cache_write_enabled: bool = False,
    cache_candidate_count: int = 5,
    pre_rerank_count: int = PRE_RERANK_COUNT,
    result_count: int = RESULT_COUNT,
) -> dict[str, Any]:
    usage = None

    def generate_fragments(*args: Any) -> Iterator[str]:
        nonlocal usage
        result = generate_response(*args)
        usage = result["usage"]
        yield result["content"]

    response = {}
    chunks = []
    for event in stream_chat_with_provider(
        provider_name=provider_name,
        api_key=api_key,
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        generate_response_stream=generate_fragments,
        web_search_enabled=web_search_enabled,
        max_web_pages=max_web_pages,
        use_cross_encoder=use_cross_encoder,
        cache_lookup_enabled=cache_lookup_enabled,
        cache_write_enabled=cache_write_enabled,
        cache_candidate_count=cache_candidate_count,
        pre_rerank_count=pre_rerank_count,
        result_count=result_count,
    ):
        if event["type"] == "chunk":
            chunks.append(event["content"])
        elif event["type"] in {"metadata", "done"}:
            response.update({key: value for key, value in event.items() if key != "type"})
    return {**response, "message": "".join(chunks).strip(), "usage": usage}


def stream_chat_with_provider(
    provider_name: str,
    api_key: str,
    messages: list[dict[str, str]],
    model: str,
    temperature: float,
    max_tokens: int | None,
    generate_response_stream: Callable[..., Iterator[str]],
    web_search_enabled: bool = True,
    max_web_pages: int = 10,
    use_cross_encoder: bool = True,
    cache_lookup_enabled: bool = False,
    cache_write_enabled: bool = False,
    cache_candidate_count: int = 5,
    pre_rerank_count: int = PRE_RERANK_COUNT,
    result_count: int = RESULT_COUNT,
) -> Iterator[dict[str, Any]]:
    request_started = perf_counter()
    yield {"type": "progress", "stage": "analyzing" if web_search_enabled else "answering"}
    context = _chat_context(web_search_enabled)
    rule = SYSTEM_RULE if web_search_enabled else FINAL_ANSWER_RULE
    request_messages = [{"role": "system", "content": f"{rule}\n{context}"}, *messages]

    generation_started = perf_counter()
    fragments, search_queries, search_action = _read_response_start(
        generate_response_stream(api_key, model, temperature, max_tokens, request_messages),
        provider_name,
    )
    chat_timings = {}
    system_data = None
    search_response = {}
    if search_queries:
        chat_timings["action_generation_seconds"] = perf_counter() - generation_started
        if web_search_enabled:
            yield {"type": "progress", "stage": "retrieving"}
            rag_started = perf_counter()
            search_response, system_data = _run_search_queries(
                queries=search_queries,
                max_web_pages=max_web_pages,
                use_cross_encoder=use_cross_encoder,
                cache_lookup_enabled=cache_lookup_enabled,
                cache_write_enabled=cache_write_enabled,
                cache_candidate_count=cache_candidate_count,
                pre_rerank_count=pre_rerank_count,
                result_count=result_count,
            )
            chat_timings["rag_total_seconds"] = perf_counter() - rag_started
            answer_instruction = (
                f"Kết quả semantic search cho các truy vấn riêng biệt:\n{system_data}\n\n"
                "Hãy trả lời câu hỏi ban đầu dựa trên các nguồn này."
            )
        else:
            answer_instruction = (
                "Tìm kiếm web đã bị tắt. Hãy trả lời dựa trên kiến thức và ngữ cảnh "
                "hiện có hoặc hỏi lại nếu cần làm rõ."
            )
        request_messages = [
            {"role": "system", "content": f"{FINAL_ANSWER_RULE}\n{context}"},
            *messages,
            {"role": "assistant", "content": search_action},
            {"role": "user", "content": answer_instruction},
        ]

    searched = bool(search_queries and web_search_enabled)
    yield {
        "type": "metadata",
        "system_data": system_data,
        "search_query": " | ".join(search_queries) if searched else None,
        "search_action": search_action if searched else None,
        "search_results": search_response.get("results", []) if searched else None,
        "search_timings": search_response.get("step_timings"),
        "search_cache_hit": search_response.get("cache_hit", False) if searched else None,
        "search_cache_cosine_score": search_response.get("cache_cosine_score"),
        "search_cached_query": search_response.get("cached_query"),
        "search_total_chunks": search_response.get("total_chunks"),
        "scraped_page_count": search_response.get("scraped_page_count"),
    }

    if search_queries:
        yield {"type": "progress", "stage": "answering_with_sources" if searched else "answering"}
        generation_started = perf_counter()
        fragments, repeated_search, _ = _read_response_start(
            generate_response_stream(api_key, model, temperature, max_tokens, request_messages),
            provider_name,
        )
        if repeated_search:
            raise HTTPException(
                status_code=502,
                detail=f"{provider_name} API requested a search while generating the final answer.",
            )

    has_message = False
    for fragment in fragments:
        if fragment:
            has_message = has_message or bool(fragment.strip())
            yield {"type": "chunk", "content": fragment}
    if not has_message:
        raise HTTPException(
            status_code=502,
            detail=f"{provider_name} API returned an empty response.",
        )

    chat_timings["answer_generation_seconds"] = perf_counter() - generation_started
    chat_timings["server_total_seconds"] = perf_counter() - request_started
    yield {"type": "done", "status": "success", "model": model, "chat_timings": chat_timings}
