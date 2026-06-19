from r_broker.services.reports import write_docx_report, write_pdf_report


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
