"""Mock users added to a new database unless NO_MOCK_DB is set. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import app as app_module
import db
import documents
import mock
import statement
from models import Chat, Document, Message, User
from schemas import Answer

INVOICES = json.loads(mock.INVOICES.read_text())
PER_USER = Counter(invoice["user"] for invoice in INVOICES)

client = TestClient(app_module.app)


@pytest.fixture
def with_mocks(monkeypatch):
    monkeypatch.delenv("NO_MOCK_DB")
    db.reset()


def login(number: str) -> dict:
    response = client.post("/auth/login", data={"username": number, "password": mock.PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def count(model) -> int:
    with Session(db.engine()) as session:
        return len(session.exec(select(model)).all())


def test_every_mock_user_can_log_in_and_sees_past_chats(with_mocks):
    for user in mock.USERS:
        number, first = user.insurance_number, user.first_name
        headers = login(number)
        assert client.get("/me", headers=headers).json()["first_name"] == first
        chats = client.get("/chats", headers=headers).json()
        assert len(chats) == 2 + PER_USER[number] - 1, "a chat for each statement but the newest"
        for chat in chats:
            messages = client.get(f"/chats/{chat['id']}/messages", headers=headers).json()
            assert messages[0]["role"] == "user" and messages[1]["role"] == "assistant"
            assert messages[1]["answer"]["sources"], "a reopened answer shows its sources"


def test_each_mock_user_has_their_preferred_language(with_mocks):
    languages = {u.insurance_number: client.get("/me", headers=login(u.insurance_number)).json()["preferred_language"] for u in mock.USERS}
    assert languages == {"1111": "de", "2222": "de", "3333": "fr", "4444": "de", "5555": "it"}


def test_a_user_who_chose_italian_has_chats_and_statements_in_italian(with_mocks):
    headers = login("5555")
    chats = client.get("/chats", headers=headers).json()
    questions = [client.get(f"/chats/{c['id']}/messages", headers=headers).json()[0]["text"] for c in chats]
    assert "Qual è la differenza tra franchigia e aliquota percentuale?" in questions
    assert "Mi può spiegare questo conteggio?" in questions
    assert not any("Abrechnung" in q or "Franchise" in q for q in questions)
    for c in chats:
        answer = client.get(f"/chats/{c['id']}/messages", headers=headers).json()[1]
        assert "Franken" not in answer["text"]
    names = [d["filename"] for d in client.get("/documents", headers=headers).json()]
    assert names and all(name.startswith("conteggio_prestazioni_") for name in names)


def test_a_user_who_chose_french_has_chats_and_statements_in_french(with_mocks):
    headers = login("3333")
    chats = client.get("/chats", headers=headers).json()
    messages = [client.get(f"/chats/{c['id']}/messages", headers=headers).json() for c in chats]
    questions = [m[0]["text"] for m in messages]
    assert "Combien me coûte un séjour à l'hôpital?" in questions
    assert "Combien dois-je payer moi-même sur ce décompte?" in questions
    assert not any("Franken" in m[1]["text"] or "Abrechnung" in m[0]["text"] for m in messages)
    names = [d["filename"] for d in client.get("/documents", headers=headers).json()]
    assert len(names) == 3 and all(name.startswith("decompte_prestations_") for name in names)


def test_every_user_has_2_to_5_statements_of_their_own():
    assert set(PER_USER) == {user.insurance_number for user in mock.USERS}
    assert all(2 <= count <= 5 for count in PER_USER.values())
    files = [(mock.FILES / invoice["file"]).read_bytes() for invoice in INVOICES]
    assert len(set(files)) == len(files)


@pytest.mark.parametrize("invoice", INVOICES, ids=lambda invoice: invoice["file"])
def test_the_voicebot_reads_each_statement_and_arrives_at_its_amounts(invoice):
    path = mock.FILES / invoice["file"]
    read = asyncio.run(documents.read(path.read_bytes(), path.name))
    printed = statement.read(read.text)
    assert printed is not None
    assert statement.split(printed) is not None
    # In the language of the user the statement is for.
    number, banner = {
        "5555": ("N. assicurato", "ESEMPIO SINTETICO"),
        "3333": ("N° d'assuré", "EXEMPLE SYNTHÉTIQUE"),
    }.get(invoice["user"], ("Versicherten-Nr.", "SYNTHETISCHES BEISPIEL"))
    assert f"{number}: {invoice['user']}" in read.text
    assert banner in read.text
    assert printed.person == next(u.name for u in mock.USERS if u.insurance_number == invoice["user"])


def test_statements_come_from_css_dated_when_they_arrived(with_mocks):
    headers = login("2222")
    stored = client.get("/documents", headers=headers).json()
    issued = {Path(i["file"]).name: i["issued"] for i in INVOICES if i["user"] == "2222"}
    assert sorted(d["filename"] for d in stored) == sorted(issued)
    assert all(d["origin"] == "insurer" for d in stored)
    assert all(d["created_at"].startswith(issued[d["filename"]]) for d in stored)
    assert [d["created_at"] for d in stored] == sorted((d["created_at"] for d in stored), reverse=True)
    for document in stored:
        response = client.get(f"/documents/{document['id']}/file", headers=headers)
        assert response.content.startswith(b"%PDF")


def test_the_newest_statement_is_unread_and_the_others_have_a_chat(with_mocks):
    headers = login("2222")
    newest, *older = client.get("/documents", headers=headers).json()
    assert newest["chat_id"] is None
    for document in older:
        messages = client.get(f"/chats/{document['chat_id']}/messages", headers=headers).json()
        assert [d["id"] for d in messages[0]["documents"]] == [document["id"]]
        assert "Franken" in messages[1]["text"]  # the split, as the voicebot words it (explanation.py)


def test_asking_about_an_unread_statement_uses_its_stored_text(with_mocks, monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    seen = []

    async def answer(question, language, session_id, history, document=None, **_options):
        seen.append(document.text)
        return Answer(text="Antwort", type="answer", language="de")

    monkeypatch.setattr(app_module.pipeline, "answer", answer)
    headers = login("2222")
    newest = client.get("/documents", headers=headers).json()[0]
    response = client.post(
        "/ask", data={"language": "de", "text": "Was muss ich zahlen?", "document_id": newest["id"]}, headers=headers
    )
    assert response.status_code == 200, response.text
    assert statement.read(seen[0]) is not None


def test_users_see_only_their_own_mock_chats(with_mocks):
    sven = {chat["id"] for chat in client.get("/chats", headers=login("1111")).json()}
    alba = {chat["id"] for chat in client.get("/chats", headers=login("3333")).json()}
    assert sven and alba and not sven & alba


def test_mock_entries_are_added_once(with_mocks):
    before = (count(User), count(Chat), count(Message), count(Document))
    db.reset()  # as at the next start of the API, with the same database
    assert mock.seed(db.engine()) == 0
    assert (count(User), count(Chat), count(Message), count(Document)) == before


def test_a_changed_mock_user_is_left_as_it_is(with_mocks):
    headers = login("2222")
    chat_id = client.get("/chats", headers=headers).json()[0]["id"]
    assert client.delete(f"/chats/{chat_id}", headers=headers).status_code == 204
    db.reset()
    db.engine()
    assert len(client.get("/chats", headers=headers).json()) == 1 + PER_USER["2222"] - 1


@pytest.mark.parametrize("value", ["1", "true", "yes"])
def test_no_mock_db_leaves_the_database_empty(monkeypatch, value):
    monkeypatch.setenv("NO_MOCK_DB", value)
    db.reset()
    assert count(User) == 0


@pytest.mark.parametrize("value", ["", "0", "false", "No"])
def test_no_mock_db_off_values_keep_the_mocks(monkeypatch, value):
    monkeypatch.setenv("NO_MOCK_DB", value)
    db.reset()
    assert count(User) == len(mock.USERS)
