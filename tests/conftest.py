"""여러 테스트 파일이 함께 쓰는 fixture 입니다. 키와 Codex 없이 실행되고, 원본 idol.db 와 photos 폴더를 바꾸지 않습니다."""

import secrets
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult

from app.agents import image_maker, tools
from app.core.config import Settings
from app.core.deps import get_llm, get_settings
from app.db import idol_store
from app.main import app
from app.services import chat_service

NOW = "2027-01-05T12:00"  # 테스트에서 쓰는 지금 시각. 정해 두면 날짜가 지나도 결과가 같습니다
TEST_SERVICE_KEY = secrets.token_urlsafe(32)
TEST_MANAGER_PASSWORD = secrets.token_urlsafe(32)


# ---------- Mock 모델 ----------
class MockIdolModel(FakeMessagesListChatModel):
    """정해 둔 메시지를 차례로 돌려주는 모델입니다. 도구를 고르는 메시지도 정해 둘 수 있습니다."""

    received: list[str] = []  # 모델이 받은 마지막 글. 비어 있으면 모델을 부르지 않은 것입니다

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        """에이전트가 도구를 알려 줄 때 부릅니다. 답이 정해져 있으므로 그대로 돌려줍니다."""
        return self

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.received.append(messages[-1].text)
        return super()._generate(messages, *args, **kwargs)


def pick_tool(name: str, **args: Any) -> AIMessage:
    """모델이 도구를 고른 메시지를 만듭니다."""
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": name}])


@pytest.fixture
def model() -> MockIdolModel:
    """답을 정하지 않은 테스트에서는 인사만 합니다. 테스트에서 model.responses 를 바꿔 답을 정합니다."""
    return MockIdolModel(responses=[AIMessage("안녕, 반가워!")])


# ---------- 임시 DB, 가짜 사진, 정해 둔 시각 ----------
def save_fake_image(prompt: str, save_path: Path, reference: Path | None = None) -> None:
    """Codex 를 부르는 대신 짧은 파일을 저장합니다."""
    save_path.write_bytes(b"fake image")


@pytest.fixture
def service_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """DB 와 사진을 임시 폴더에 두고, 사진 만들기와 시각을 테스트용으로 바꿉니다."""
    monkeypatch.setattr(idol_store, "DB_PATH", tmp_path / "idol.db")
    monkeypatch.setattr(tools, "PHOTO_DIR", tmp_path)
    monkeypatch.setattr(image_maker, "make_image", save_fake_image)
    for module in (tools, chat_service):  # from 으로 이름을 가져다 쓴 파일마다 바꿉니다
        monkeypatch.setattr(module, "korea_now", lambda: NOW)
    return tmp_path


# ---------- 요청 보내기 ----------
@pytest.fixture
def client(service_files: Path, model: MockIdolModel) -> Iterator[TestClient]:
    """임시 DB 와 Mock 모델을 쓰는 서비스에 요청을 보냅니다."""
    # .env 에 다른 값이 있어도 결과가 같습니다
    app.dependency_overrides[get_settings] = lambda: Settings(
        photo_limit=3, model_call_limit=5, service_api_key=TEST_SERVICE_KEY, manager_password=TEST_MANAGER_PASSWORD
    )
    app.dependency_overrides[get_llm] = lambda: model
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def join(client: TestClient, login_id: str) -> dict[str, str]:
    """팬으로 가입하고 로그인해 요청에 넣을 헤더를 돌려줍니다."""
    account = {"login_id": login_id, "password": "test1234"}
    client.post("/signup", json={**account, "nickname": login_id})
    return {
        "Authorization": f"Bearer {client.post('/login', json=account).json()['token']}",
        "X-API-Key": TEST_SERVICE_KEY,
    }


@pytest.fixture
def fan(client: TestClient) -> dict[str, str]:
    """로그인한 팬의 헤더입니다."""
    return join(client, "fan")
