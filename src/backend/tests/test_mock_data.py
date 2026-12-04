"""Mock users added to a new database unless NO_MOCK_DB is set. Run from src/backend: uv run pytest"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import app as app_module
import db
import mock_data
from models import Chat, Document, Message, User

client = TestClient(app_module.app)


@pytest.fixture
def with_mocks(monkeypatch):
    monkeypatch.delenv("NO_MOCK_DB")
    db.reset()


def login(number: str) -> dict:
    response = client.post("/auth/login", data={"username": number, "password": mock_data.PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def count(model) -> int:
    with Session(db.engine()) as session:
        return len(session.exec(select(model)).all())


def test_every_mock_user_can_log_in_and_sees_past_chats(with_mocks):
    for number, first, _ in mock_data.USERS:
        headers = login(number)
        assert client.get("/me", headers=headers).json()["first_name"] == first
        chats = client.get("/chats", headers=headers).json()
        assert len(chats) == 3
        assert chats[0]["title"] == mock_data.BILL_QUESTION  # the most recent one
        messages = client.get(f"/chats/{chats[-1]['id']}/messages", headers=headers).json()
        assert messages[0]["role"] == "user" and messages[1]["role"] == "assistant"
        assert messages[1]["answer"]["sources"], "a reopened answer shows its sources"


def test_the_statement_of_benefits_can_be_downloaded(with_mocks):
    headers = login("1111")
    [document] = client.get("/documents", headers=headers).json()
    assert document["chat_title"] == mock_data.BILL_QUESTION
    response = client.get(f"/documents/{document['id']}/file", headers=headers)
    assert response.content == mock_data.BILL.read_bytes()


def test_users_see_only_their_own_mock_chats(with_mocks):
    sven = {chat["id"] for chat in client.get("/chats", headers=login("1111")).json()}
    alba = {chat["id"] for chat in client.get("/chats", headers=login("3333")).json()}
    assert sven and alba and not sven & alba


def test_mock_entries_are_added_once(with_mocks):
    before = (count(User), count(Chat), count(Message), count(Document))
    db.reset()  # as at the next start of the API, with the same database
    assert mock_data.seed(db.engine()) == 0
    assert (count(User), count(Chat), count(Message), count(Document)) == before


def test_a_changed_mock_user_is_left_as_it_is(with_mocks):
    headers = login("2222")
    chat_id = client.get("/chats", headers=headers).json()[0]["id"]
    assert client.delete(f"/chats/{chat_id}", headers=headers).status_code == 204
    db.reset()
    db.engine()
    assert len(client.get("/chats", headers=headers).json()) == 2


@pytest.mark.parametrize("value", ["1", "true", "yes"])
def test_no_mock_db_leaves_the_database_empty(monkeypatch, value):
    monkeypatch.setenv("NO_MOCK_DB", value)
    db.reset()
    assert count(User) == 0


@pytest.mark.parametrize("value", ["", "0", "false", "No"])
def test_no_mock_db_off_values_keep_the_mocks(monkeypatch, value):
    monkeypatch.setenv("NO_MOCK_DB", value)
    db.reset()
    assert count(User) == len(mock_data.USERS)
