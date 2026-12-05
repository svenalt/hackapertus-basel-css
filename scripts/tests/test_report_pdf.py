"""Tests for scripts/report_pdf.py: what it does to the page before Chrome prints it.

Run from the repo root: uv run --no-project --with pytest pytest scripts/tests
"""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "report_pdf.py"
spec = importlib.util.spec_from_file_location("report_pdf", SCRIPT)
report_pdf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report_pdf)


def test_a_picture_of_the_repository_is_written_into_the_page(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "loop.svg").write_text("<svg/>")
    body = report_pdf.prepare('<p><img alt="The loop" src="docs/loop.svg" /></p>', tmp_path)
    assert 'src="data:image/svg+xml;base64,' in body
    assert "docs/loop.svg" not in body


def test_a_link_to_a_file_of_the_repository_becomes_its_text():
    body = report_pdf.prepare('<p>Details: <a href="src/backend/README.md#run">src/backend/README.md</a>.</p>', Path("."))
    assert body == "<p>Details: src/backend/README.md.</p>"


def test_a_link_to_the_web_stays():
    link = '<a href="https://hackapertus.ch/">Hack Apertus</a>'
    assert report_pdf.prepare(link, Path(".")) == link


def test_the_references_start_a_page():
    body = report_pdf.prepare("<h2>6. Reproducibility</h2><h2>References</h2>", Path("."))
    assert body == '<h2>6. Reproducibility</h2><h2 class="references">References</h2>'


def test_a_pdf_counts_as_written_only_with_its_end(tmp_path):
    pdf = tmp_path / "report.pdf"
    assert not report_pdf.complete(pdf)
    pdf.write_bytes(b"%PDF-1.4\n1 0 obj")
    assert not report_pdf.complete(pdf)
    pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n%%EOF\n")
    assert report_pdf.complete(pdf)
