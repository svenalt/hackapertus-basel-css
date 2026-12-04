"""Documents sent with a question: reading PDFs and images, and how /ask and the pipeline use the text.
Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
import base64
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter

import app as app_module
import documents
import pipeline
import prompts
from schemas import Answer
from test_pipeline import fake_llm, kb, numbers, reply  # noqa: F401  (kb is a fixture)

client = TestClient(app_module.app)
BILL = ["Praxis Dr. med. Muster, Basel", "Konsultation CHF 59.40", "Labor CHF 24.00", "Total CHF 83.40"]


def text_pdf(*pages: list[str]) -> bytes:
    """A PDF with a text layer, one list of ASCII lines per page."""
    objects = {1: "<< /Type /Catalog /Pages 2 0 R >>", 3: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    kids = []
    for number, lines in enumerate(pages, start=2):
        content, page = 2 * number, 2 * number + 1
        stream = "BT /F1 12 Tf 50 780 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET"
        objects[content] = f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"
        objects[page] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content} 0 R >>"
        )
        kids.append(f"{page} 0 R")
    objects[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n{objects[number]}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {max(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(
        f"{offsets[number]:010d} 00000 n \n" if number in offsets else "0000000000 65535 f \n"
        for number in range(1, max(objects) + 1)
    ).encode()
    return out + f"trailer\n<< /Size {max(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def image_bytes(size=(400, 200), image_format="PNG", **save) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, image_format, **save)
    return buffer.getvalue()


@pytest.fixture
def model_reads(monkeypatch):
    """Replaces the image-reading model call; returns the images it was given."""
    seen = []

    async def read_image(image):
        seen.append(image)
        return "Total CHF 83.40", False

    monkeypatch.setattr(documents, "_read_image", read_image)
    return seen


def read(data: bytes, filename="dokument") -> documents.DocumentText:
    return asyncio.run(documents.read(data, filename))


def test_pdf_text_layer_is_read_without_the_model(model_reads):
    result = read(text_pdf(BILL), "rechnung.pdf")
    assert result.kind == "pdf"
    assert result.pages == 1
    assert "Total CHF 83.40" in result.text
    assert not result.truncated
    assert model_reads == []


def test_scanned_pdf_page_goes_to_the_model(model_reads):
    result = read(image_bytes(image_format="PDF"))
    assert result.kind == "pdf"
    assert result.text == "Total CHF 83.40"
    assert len(model_reads) == 1


def test_photo_goes_to_the_model(model_reads):
    result = read(image_bytes(image_format="JPEG"), "foto.jpg")
    assert (result.kind, result.pages, result.text) == ("image", 1, "Total CHF 83.40")


def test_pages_beyond_the_limit_are_left_out(model_reads, monkeypatch):
    monkeypatch.setattr(documents, "MAX_PAGES", 2)
    result = read(text_pdf(*[[f"Seite {page} mit genug Text darauf"] for page in range(1, 5)]))
    assert result.pages == 2
    assert result.truncated
    assert "Seite 3" not in result.text


def test_long_text_is_cut(model_reads, monkeypatch):
    monkeypatch.setattr(documents, "MAX_CHARS", 30)
    result = read(text_pdf(BILL))
    assert len(result.text) == 30
    assert result.truncated


@pytest.mark.parametrize(
    "data",
    [b"Hallo, das ist Text", b"GIF89a....", image_bytes(image_format="BMP")],
    ids=["plain text", "gif", "bmp"],
)
def test_other_formats_are_unsupported(data):
    with pytest.raises(documents.UnsupportedDocument):
        read(data)


def test_damaged_pdf_is_invalid():
    with pytest.raises(documents.InvalidDocument):
        read(b"%PDF-1.7\nkaputt")


def test_password_protected_pdf_is_invalid():
    writer = PdfWriter(clone_from=io.BytesIO(text_pdf(BILL)))
    writer.encrypt("geheim")
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(documents.InvalidDocument, match="password"):
        read(buffer.getvalue())


def test_document_without_text_is_invalid(monkeypatch):
    async def nothing(image):
        return "", False

    monkeypatch.setattr(documents, "_read_image", nothing)
    with pytest.raises(documents.InvalidDocument, match="no text"):
        read(image_bytes())


def test_image_with_too_many_pixels_is_invalid(monkeypatch):
    monkeypatch.setattr(documents, "MAX_PIXELS", 1000)
    with pytest.raises(documents.InvalidDocument, match="pixels"):
        read(image_bytes())


def model_answering(monkeypatch, content: str, requests: list) -> None:
    """The gateway as a mock transport, answering every request with content."""
    real_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})

    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))


def test_photo_is_sent_upright_and_smaller(monkeypatch):
    requests = []
    model_answering(monkeypatch, "Total CHF 83.40", requests)
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: the camera was turned, the picture must be turned 90 degrees
    photo = image_bytes((4000, 3000), "JPEG", exif=exif)

    assert read(photo).text == "Total CHF 83.40"
    url = requests[0]["messages"][1]["content"][1]["image_url"]["url"]
    assert url.startswith("data:image/jpeg;base64,")
    sent = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert sent.size == (1200, 1600)


def test_model_finding_no_text(monkeypatch):
    model_answering(monkeypatch, "KEIN TEXT.", [])
    with pytest.raises(documents.InvalidDocument, match="no text"):
        read(image_bytes())


def test_unreachable_model(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    real_client = httpx.AsyncClient

    def refuse(request):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(refuse), **kwargs))
    with pytest.raises(documents.ReadingFailed):
        read(image_bytes())


# POST /ask with a document


@pytest.fixture
def answered(monkeypatch):
    """No external services; returns the arguments pipeline.answer was called with."""
    for name in ("STT_URL", "API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")  # the demo backend (default) skips pipeline.answer
    calls = []

    async def answer(question, language, session_id, history=(), document=None):
        calls.append({"question": question, "document": document})
        return Answer(text="Antwort", type="answer", language="de")

    monkeypatch.setattr(pipeline, "answer", answer)
    return calls


def ask(files: dict, text="Was muss ich davon selber zahlen?"):
    return client.post("/ask", data={"language": "de", "text": text}, files=files)


def test_ask_with_a_pdf(answered):
    response = ask({"document": ("rechnung.pdf", text_pdf(BILL), "application/pdf")})
    assert response.status_code == 200
    body = response.json()
    assert body["document"]["kind"] == "pdf"
    assert body["document"]["filename"] == "rechnung.pdf"
    assert "Total CHF 83.40" in body["document"]["text"]
    assert "document_seconds" in body["timings"]
    assert "Total CHF 83.40" in answered[0]["document"]


def test_ask_with_a_photo_without_gateway(answered):
    response = ask({"document": ("foto.png", image_bytes(), "image/png")})
    assert response.status_code == 200
    assert response.json()["document"]["text"].startswith("(Platzhalter")


def test_ask_without_a_document(answered):
    response = ask({"document": ("", b"", "application/octet-stream")})  # browsers send an empty part
    assert response.status_code == 200
    assert response.json()["document"] is None
    assert answered[0]["document"] is None


def test_a_document_needs_a_question(answered):
    response = client.post(
        "/ask", data={"language": "de"}, files={"document": ("rechnung.pdf", text_pdf(BILL), "application/pdf")}
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "document, status",
    [
        (("notiz.txt", b"Hallo", "text/plain"), 415),
        (("rechnung.pdf", b"%PDF-1.7\nkaputt", "application/pdf"), 422),
    ],
    ids=["unsupported", "damaged"],
)
def test_ask_with_an_unusable_document(answered, document, status):
    response = ask({"document": document})
    assert response.status_code == status
    assert answered == []


def test_ask_rejects_an_oversized_document(answered, monkeypatch):
    monkeypatch.setattr(app_module, "MAX_DOCUMENT_BYTES", 10)
    response = ask({"document": ("rechnung.pdf", b"%PDF-" + b"x" * 10, "application/pdf")})
    assert response.status_code == 413


def test_ask_when_the_model_cannot_read(answered, monkeypatch):
    async def fail(data, filename):
        raise documents.ReadingFailed("gateway down")

    monkeypatch.setattr(documents, "read", fail)
    response = ask({"document": ("foto.png", image_bytes(), "image/png")})
    assert response.status_code == 502


# The pipeline with a document


def test_bill_total_from_the_document_is_split(kb, monkeypatch):  # noqa: F811
    calls = fake_llm(monkeypatch, reply("Sie zahlen die 83.40 Franken selbst.", ["Q1"]), numbers(83.40, 300))
    result = asyncio.run(
        pipeline.answer("Meine Franchise ist 300 Franken. Was zahle ich?", "de", None, (), "\n".join(BILL))
    )
    assert result.calculation.invoice_chf == 83.40
    assert result.calculation.insured_pays_chf == 83.40
    assert prompts.NUMBERS_DOCUMENT in calls[0]["user"]
    assert prompts.ANSWER_DOCUMENT in calls[1]["user"]
    assert "Total CHF 83.40" in calls[1]["user"]


def test_amounts_of_the_document_are_not_invented(kb, monkeypatch):  # noqa: F811
    fake_llm(monkeypatch, reply("Das Labor kostete 24 Franken.", ["Q1"]), numbers(None, None))
    result = asyncio.run(pipeline.answer("Was steht auf der Rechnung?", "de", None, (), "\n".join(BILL)))
    assert result.type == "answer"
    assert "24 Franken" in result.text


def test_number_prompt_without_a_document_is_unchanged():
    assert prompts.numbers_user(["Rechnung 200"]) == "Rechnung 200"
    assert prompts.numbers_user(["Rechnung 200"], document="Total 83.40").endswith("AKTUELLE FRAGE: «Rechnung 200»")
