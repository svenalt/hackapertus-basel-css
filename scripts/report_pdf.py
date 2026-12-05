# /// script
# requires-python = ">=3.10"
# dependencies = ["markdown-it-py>=3", "pypdf>=4"]
# ///
"""Prints technical_report.md as the PDF of the submission.

The report is turned into a page and printed by Chrome on A4. The references start on
a page of their own, because the limit of the submission is 6 pages without them. The
script prints how many pages the report has before the references and ends with an
error when they are more than 6.

Run from the repo root:

    uv run scripts/report_pdf.py                  writes NoRiskNoPrompt_Report.pdf
    uv run scripts/report_pdf.py path/to/out.pdf

Pictures of the report are written into the page, and links to files of the repository
become plain text, so the PDF holds no path of the machine it was made on. Chrome is
taken from CHROME_PATH, else from its usual place on a Mac. The fonts are fonts of the
system (Avenir Next on a Mac, else Helvetica or Arial): Chrome writes a variable web
font such as the one of the pitch deck into a PDF as a drawing of each letter (Type 3),
not as a font.
"""

from __future__ import annotations

import base64
import html as html_lib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "technical_report.md"
OUTPUT = ROOT / "NoRiskNoPrompt_Report.pdf"
CHROME = os.environ.get("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
MOST_PAGES = 6
REFERENCES = "References"
TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg"}

STYLE = """
@page {
  size: A4;
  margin: 16mm 16mm 17mm;
  @bottom-left { content: "FOOTER"; font: 7.5pt 'Avenir Next', 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #9db0cc; }
  @bottom-right { content: counter(page) " / " counter(pages); font: 7.5pt 'Avenir Next', 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #9db0cc; }
}
* { box-sizing: border-box; }
body { margin: 0; font: 9.3pt/1.38 'Avenir Next', 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #1f2d45; }
h1, h2, h3 { color: #00327d; break-after: avoid; line-height: 1.2; }
h1 { font-size: 19pt; margin: 0 0 7pt; }
h2 { font-size: 13pt; margin: 14pt 0 5pt; padding-bottom: 2.5pt; border-bottom: 1.2pt solid #00a4e0; }
h3 { font-size: 10.4pt; margin: 10pt 0 3pt; color: #0078bb; }
h2.references { break-before: page; margin-top: 0; }
p { margin: 0 0 5.5pt; orphans: 2; widows: 2; }
ul, ol { margin: 0 0 5.5pt; padding-left: 14pt; }
li { margin-bottom: 2pt; }
li > p { margin-bottom: 2pt; }
strong { color: #00327d; }
h1 + ul { list-style: none; padding: 7pt 10pt; margin-bottom: 4pt; background: #f2f5fa; border-left: 2.5pt solid #00a4e0; }
h1 + ul li { margin: 0 0 1pt; }
table { width: 100%; border-collapse: collapse; margin: 5pt 0 8pt; font-size: 7.8pt; line-height: 1.3; }
th { text-align: left; color: #00327d; background: #e8eef6; }
th, td { padding: 2.6pt 4.5pt; vertical-align: top; border-bottom: 0.5pt solid #d5dfee; }
tr { break-inside: avoid; }
code { font: 0.88em Menlo, Consolas, monospace; overflow-wrap: anywhere; color: #00327d; }
pre { margin: 5pt 0 8pt; padding: 7pt 9pt; background: #f7f7f4; border-left: 2.5pt solid #00a4e0; break-inside: avoid; }
pre code { font-size: 7.3pt; line-height: 1.3; white-space: pre; overflow-wrap: normal; color: #1f2d45; }
img { display: block; max-width: 72%; margin: 5pt auto 7pt; }
a { color: #0078bb; text-decoration: none; }
"""


def data_uri(file: Path) -> str:
    return f"data:{TYPES[file.suffix]};base64,{base64.b64encode(file.read_bytes()).decode('ascii')}"


def prepare(body: str, root: Path) -> str:
    """The report as HTML without anything that points at the machine: pictures are
    written into the page, links to files of the repository become their text, and the
    heading of the references is marked so it starts a page."""

    def picture(match: re.Match) -> str:
        source = match.group(2)
        if re.match(r"(https?:|data:)", source):
            return match.group(0)
        return f"{match.group(1)}{data_uri(root / source)}{match.group(3)}"

    def link(match: re.Match) -> str:
        return match.group(0) if re.match(r"(https?:|mailto:)", match.group(1)) else match.group(2)

    body = re.sub(r'(<img\b[^>]*\bsrc=")([^"]+)(")', picture, body)
    body = re.sub(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>(.*?)</a>', link, body, flags=re.S)
    return body.replace(f"<h2>{REFERENCES}</h2>", f'<h2 class="references">{REFERENCES}</h2>')


def page(markdown_text: str, root: Path = ROOT) -> str:
    from markdown_it import MarkdownIt

    # CommonMark with tables, as GitHub reads the file.
    body = prepare(MarkdownIt("commonmark").enable("table").render(markdown_text), root)
    heading = re.search(r"<h1>(.*?)</h1>", body, flags=re.S)
    title = html_lib.unescape(re.sub(r"<[^>]+>", "", heading.group(1))) if heading else "Technical report"
    footer = title.replace("\\", "\\\\").replace('"', '\\"')
    style = STYLE.replace("FOOTER", footer)
    return (
        f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>{html_lib.escape(title)}</title>'
        f"<style>{style}</style></head><body>{body}</body></html>\n"
    )


def print_pdf(page_html: str, output: Path) -> None:
    if not Path(CHROME).exists():
        sys.exit(f"Chrome not found at {CHROME}. Set CHROME_PATH.")
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "report.html"
        printed = Path(folder) / "report.pdf"
        source.write_text(page_html, encoding="utf-8")
        chrome = subprocess.Popen(
            [CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
             f"--user-data-dir={folder}/profile", f"--print-to-pdf={printed}", source.as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        # Chrome does not always end after it has printed, so the file is watched, not the process.
        end = time.monotonic() + 90
        while time.monotonic() < end and chrome.poll() is None and not complete(printed):
            time.sleep(0.2)
        if chrome.poll() is None:
            chrome.terminate()
            try:
                chrome.wait(timeout=10)
            except subprocess.TimeoutExpired:
                chrome.kill()
                chrome.wait()
        if not complete(printed):
            sys.exit("Chrome did not write the PDF.")
        shutil.copyfile(printed, output)


def complete(pdf: Path) -> bool:
    """Whether the file is a PDF that Chrome has finished writing."""
    return pdf.exists() and pdf.read_bytes().rstrip().endswith(b"%%EOF")


def pages_before_references(output: Path) -> tuple[int, int]:
    """Pages of the report without its references, and all pages."""
    from pypdf import PdfReader

    pages = PdfReader(str(output)).pages
    for number, pdf_page in enumerate(pages):
        lines = [line.strip() for line in (pdf_page.extract_text() or "").splitlines() if line.strip()]
        # The footer of the page comes first in the text of a page.
        if REFERENCES in lines[:3]:
            return number, len(pages)
    return len(pages), len(pages)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    output = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUTPUT
    print_pdf(page(REPORT.read_text(encoding="utf-8")), output)
    report_pages, all_pages = pages_before_references(output)
    print(f"{output.name}: {report_pages} pages before the references, {all_pages} in all (limit: {MOST_PAGES}).")
    if report_pages > MOST_PAGES:
        sys.exit(f"The report is {report_pages - MOST_PAGES} page(s) too long.")


if __name__ == "__main__":
    main()
