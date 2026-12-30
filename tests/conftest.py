from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agents import tools as agent_tools_module
from app.core import auth, database
from app.core.agent import get_agent
from app.core.security import token_digest
from app.db import agent_tools
from app.main import app
from app.services import auth as auth_service
from app.services import chats


class Clock:
    def __init__(self):
        self.value = datetime(2027, 1, 10, 12, tzinfo=ZoneInfo("Asia/Seoul"))

    def advance_day(self):
        self.value += timedelta(days=1)


class FakeAgent:
    def __init__(self):
        self.calls = []

    def invoke(self, inputs, *, context, **kwargs):
        self.calls.append({"inputs": inputs, "context": context})
        return {"messages": [AIMessage(content="안녕, 반가워!")]}


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock.value if tz is None else clock.value.astimezone(tz)

    monkeypatch.setattr(chats, "datetime", FixedDatetime)
    monkeypatch.setattr(agent_tools_module, "datetime", FixedDatetime)
    for module in (agent_tools, auth, auth_service):
        monkeypatch.setattr(module, "time", SimpleNamespace(time=lambda: clock.value.timestamp()))
    return clock


@pytest.fixture
def fake_agent():
    return FakeAgent()


@pytest.fixture
def photo_calls(monkeypatch, tmp_path):
    calls = []

    def generate_photo(*args):
        calls.append(args)
        return "/photos/test.png"

    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    monkeypatch.setattr(agent_tools_module, "generate_photo", generate_photo)
    monkeypatch.setattr(agent_tools_module, "PHOTO_DIR", photo_dir)
    monkeypatch.setattr(chats, "PHOTO_DIR", photo_dir)
    return calls


@pytest.fixture
def client(monkeypatch, tmp_path, clock, fake_agent, photo_calls):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.sqlite")
    app.dependency_overrides[get_agent] = lambda: fake_agent
    try:
        with TestClient(app) as client:
            with database.connect_db() as connection:
                for number in (1, 2):
                    connection.execute(
                        "INSERT INTO users (user_number, username, password_hash, nickname, role) VALUES (?, ?, ?, ?, 'fan')",
                        (number + 100, f"fan{number}", "unused", f"팬{number}"),
                    )
                    connection.execute(
                        "INSERT INTO tokens (token_hash, user_number, expires_at) VALUES (?, ?, ?)",
                        (token_digest(f"token{number}"), number + 100, int(clock.value.timestamp()) + 10 * 86400),
                    )
                connection.commit()
            yield client
    finally:
        app.dependency_overrides.pop(get_agent, None)


@pytest.fixture
def headers():
    return lambda fan=1: {"Authorization": f"Bearer token{fan}"}
