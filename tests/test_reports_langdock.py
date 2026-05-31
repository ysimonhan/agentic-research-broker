from deep_research_broker.cli import main
from deep_research_broker.services.langdock import write_langdock_bundle
from deep_research_broker.services.reports import write_docx_report, write_pdf_report


def test_report_writers_create_files(tmp_path) -> None:
    result = {
        "final_answer": "Synthetic answer.",
        "citations": [{"index": 1, "title": "Example", "url": "https://example.com"}],
        "usage": {"total_tokens": 12},
    }

    docx_path = write_docx_report(
        prompt="Analyze a synthetic market.",
        preset="deep-research",
        result=result,
        output_path=tmp_path / "report.docx",
    )
    pdf_path = write_pdf_report(
        prompt="Analyze a synthetic market.",
        preset="deep-research",
        result=result,
        output_path=tmp_path / "report.pdf",
    )

    assert docx_path.exists()
    assert pdf_path.exists()


def test_langdock_bundle_renderer_writes_expected_files(tmp_path) -> None:
    files = write_langdock_bundle(tmp_path, broker_url="https://example.test")

    names = {path.name for path in files}
    assert "start_research_action.js" in names
    assert "get_result_action.js" in names
    assert "start-research-config.json" in names
    assert (
        (tmp_path / "start_research_action.js")
        .read_text(encoding="utf-8")
        .count("https://example.test")
    )


def test_cli_renders_langdock_bundle(tmp_path) -> None:
    exit_code = main(
        [
            "render-langdock",
            "--out-dir",
            str(tmp_path / "bundle"),
            "--broker-url",
            "https://example.test",
        ]
    )

    assert exit_code == 0
    assert (tmp_path / "bundle" / "README.md").exists()
