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
        assert len(chats) == 2 + PER_USER[number]
        for chat in chats:
            messages = client.get(f"/chats/{chat['id']}/messages", headers=headers).json()
            assert messages[0]["role"] == "user" and messages[1]["role"] == "assistant"
            assert messages[1]["answer"]["sources"], "a reopened answer shows its sources"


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
    assert f"Versicherten-Nr.: {invoice['user']}" in read.text
    assert "SYNTHETISCHES BEISPIEL" in read.text


def test_statements_are_stored_with_their_chat_and_the_answer_names_the_amounts(with_mocks):
    headers = login("2222")
    stored = client.get("/documents", headers=headers).json()
    assert sorted(d["filename"] for d in stored) == sorted(
        Path(i["file"]).name for i in INVOICES if i["user"] == "2222"
    )
    document = stored[0]
    response = client.get(f"/documents/{document['id']}/file", headers=headers)
    assert response.content.startswith(b"%PDF")
    messages = client.get(f"/chats/{document['chat_id']}/messages", headers=headers).json()
    assert messages[0]["document"]["filename"] == document["filename"]
    assert "Franken" in messages[1]["text"]  # the split, as the voicebot words it (explanation.py)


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
    assert len(client.get("/chats", headers=headers).json()) == 1 + PER_USER["2222"]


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
