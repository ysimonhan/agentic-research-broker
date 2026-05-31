"""Normalize provider-specific research responses into stable domain objects."""

from __future__ import annotations

from typing import Any

from deep_research_broker.domain.models import Citation, ResearchResult


def _extract_response_body(response: dict[str, Any]) -> dict[str, Any]:
    nested = response.get("response_json")
    if isinstance(nested, dict):
        return nested
    return response


def _collect_output_text(output: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for item in output:
        if item.get("type") != "message":
            continue
        contents = item.get("content")
        if not isinstance(contents, list):
            contents = item.get("contents", [])
        for content in contents:
            if content.get("type") in {"output_text", "text"}:
                text = content.get("text") or content.get("value") or ""
                if text:
                    parts.append(str(text).strip())
    return "\n\n".join(part for part in parts if part).strip()


def _collect_final_answer(response: dict[str, Any], output_text: str) -> str:
    if output_text:
        return output_text
    if response.get("output_text"):
        return str(response["output_text"]).strip()
    output = response.get("output", [])
    for item in reversed(output):
        contents = item.get("content")
        if not isinstance(contents, list):
            contents = item.get("contents", [])
        for content in reversed(contents):
            text = content.get("text") or content.get("value")
            if text:
                return str(text).strip()
    return ""


def _collect_citations(response: dict[str, Any]) -> list[Citation]:
    raw_citations = response.get("citations") or response.get("search_results") or []
    if not raw_citations:
        raw_citations = _collect_output_citations(response.get("output") or [])

    citations: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    for item in raw_citations:
        title = str(item.get("title") or item.get("name") or f"Source {len(citations) + 1}")
        url = str(item.get("url") or item.get("link") or "")
        snippet = str(item.get("snippet") or item.get("text") or "")
        dedupe_key = (title, url)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        citations.append(
            Citation(
                index=len(citations) + 1,
                title=title,
                url=url,
                snippet=snippet,
            )
        )
    return citations


def _collect_output_citations(output: list[dict[str, Any]]) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    for item in output:
        item_type = item.get("type")
        if item_type == "search_results":
            results = item.get("results")
            if isinstance(results, list):
                citations.extend(result for result in results if isinstance(result, dict))
        if item_type == "fetch_url_results":
            contents = item.get("contents")
            if isinstance(contents, list):
                citations.extend(result for result in contents if isinstance(result, dict))
    return citations


def _collect_reasoning_trace(response: dict[str, Any]) -> list[str]:
    trace: list[str] = []
    for item in response.get("output", []):
        item_type = item.get("type")
        if item_type in {
            "reasoning",
            "web_search_call",
            "fetch_url_call",
            "search_results",
            "fetch_url_results",
        }:
            trace.append(_stringify_trace_item(item))
    return trace


def _stringify_trace_item(item: dict[str, Any]) -> str:
    item_type = item.get("type", "event")
    if item_type == "reasoning":
        summary = item.get("summary")
        if isinstance(summary, list):
            texts = [str(part.get("text", "")).strip() for part in summary if part.get("text")]
            if texts:
                return "Reasoning: " + " ".join(texts)
        return "Reasoning step recorded."
    if item_type == "web_search_call":
        action = item.get("action") or {}
        return f"Web search: {action.get('query', 'query unavailable')}"
    if item_type == "search_results":
        queries = item.get("queries")
        if isinstance(queries, list) and queries:
            return "Web search: " + " | ".join(str(query) for query in queries)
        return "Web search completed."
    if item_type == "fetch_url_call":
        action = item.get("action") or {}
        return f"Fetch URL: {action.get('url', 'url unavailable')}"
    if item_type == "fetch_url_results":
        contents = item.get("contents")
        if isinstance(contents, list) and contents:
            urls = [
                str(content.get("url"))
                for content in contents
                if isinstance(content, dict) and content.get("url")
            ]
            if urls:
                return "Fetch URL: " + " | ".join(urls[:3])
        return "Fetch URL completed."
    return f"Trace event: {item_type}"


def normalize_response(response: dict[str, Any], *, prompt: str, preset: str) -> ResearchResult:
    """Normalize a raw provider response into the broker's domain model."""
    response_body = _extract_response_body(response)
    output = response_body.get("output") or []
    output_text = str(response_body.get("output_text") or "").strip() or _collect_output_text(
        output
    )
    final_answer = _collect_final_answer(response_body, output_text)
    return ResearchResult(
        preset=preset,
        prompt=prompt,
        response_id=str(response_body.get("id") or ""),
        model=str(response_body.get("model") or response_body.get("provider") or ""),
        output_text=output_text,
        final_answer=final_answer,
        citations=_collect_citations(response_body),
        reasoning_trace=_collect_reasoning_trace(response_body),
        usage=response_body.get("usage") or {},
        raw_response=response,
    )


def build_markdown_preview(result: ResearchResult) -> str:
    """Build a compact markdown preview for CLI and smoke output."""
    lines = [
        f"# {result.preset}",
        "",
        "## Answer",
        "",
        result.final_answer or result.output_text or "_No answer text returned._",
    ]
    if result.citations:
        lines.extend(["", "## Sources", ""])
        for citation in result.citations:
            snippet = f" - {citation.snippet}" if citation.snippet else ""
            lines.append(f"{citation.index}. [{citation.title}]({citation.url}){snippet}")
    if result.reasoning_trace:
        lines.extend(["", "## Research Trace", ""])
        lines.extend(f"- {entry}" for entry in result.reasoning_trace[:10])
    return "\n".join(lines).strip() + "\n"
