from deep_research_broker.domain.normalize import build_markdown_preview, normalize_response


def test_normalize_response_extracts_text_citations_and_trace() -> None:
    response = {
        "id": "resp_123",
        "model": "research-model",
        "output": [
            {"type": "web_search_call", "action": {"query": "example query"}},
            {
                "type": "message",
                "content": [
                    {"type": "output_text", "text": "Final answer paragraph one."},
                    {"type": "output_text", "text": "Final answer paragraph two."},
                ],
            },
        ],
        "citations": [
            {"title": "Example Source", "url": "https://example.com", "snippet": "Useful snippet."}
        ],
        "usage": {"output_tokens": 321},
    }

    result = normalize_response(response, prompt="test prompt", preset="deep-research")

    assert result.response_id == "resp_123"
    assert result.model == "research-model"
    assert "paragraph one" in result.output_text
    assert result.final_answer == result.output_text
    assert result.citations[0].title == "Example Source"
    assert result.reasoning_trace == ["Web search: example query"]


def test_markdown_preview_contains_sections() -> None:
    result = normalize_response(
        {
            "id": "resp_456",
            "model": "research-model",
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": "Answer body"}]}
            ],
            "citations": [{"title": "Doc", "url": "https://example.com"}],
        },
        prompt="test",
        preset="advanced-deep-research",
    )

    preview = build_markdown_preview(result)

    assert "# advanced-deep-research" in preview
    assert "## Answer" in preview
    assert "[Doc](https://example.com)" in preview
