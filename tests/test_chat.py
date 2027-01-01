"""대화 API 의 테스트입니다. 항목은 docs/test-plan.md 의 표와 같습니다."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agents import tools
from app.db import idol_store
from tests.conftest import MockIdolModel, join, pick_tool


def read_events(client: TestClient, headers: dict[str, str], message: str) -> list[tuple[str, dict[str, Any]]]:
    """실시간 대화에 말을 보내고, 받은 이벤트를 (이름, 내용) 의 목록으로 돌려줍니다."""
    text = client.post("/chat/stream", json={"idol_number": 1, "message": message}, headers=headers).text
    names = [line.removeprefix("event: ") for line in text.splitlines() if line.startswith("event: ")]
    contents = [json.loads(line.removeprefix("data: ")) for line in text.splitlines() if line.startswith("data: ")]
    return list(zip(names, contents, strict=True))


# 한 번에 답하는 API 와 실시간 API 에 같은 테스트를 합니다
both_chats = pytest.mark.parametrize("path", ["/chat", "/chat/stream"])


# ---------- 1. 막아야 할 요청 ----------
@both_chats
def test_chat_without_login(client: TestClient, model: MockIdolModel, path: str) -> None:
    """로그인하지 않으면 401 이고 모델을 부르지 않습니다."""
    assert client.post(path, json={"idol_number": 1, "message": "안녕"}).status_code == 401
    assert model.received == []


@both_chats
@pytest.mark.parametrize(
    ("idol_number", "message", "status_code"),
    [(999, "안녕", 404), (1, "", 422), (1, "   ", 422)],
    ids=["no-idol", "empty", "blank"],
)
def test_bad_chat(
    client: TestClient,
    fan: dict[str, str],
    model: MockIdolModel,
    path: str,
    idol_number: int,
    message: str,
    status_code: int,
) -> None:
    """없는 아이돌은 404, 비어 있거나 공백만 있는 말은 422 이고 모델을 부르지 않습니다."""
    response = client.post(path, json={"idol_number": idol_number, "message": message}, headers=fan)
    assert response.status_code == status_code
    assert model.received == []


# ---------- 2. 이벤트의 순서 ----------
def test_greeting_events(client: TestClient, fan: dict[str, str]) -> None:
    """인사에는 안내 없이 글과 끝만 옵니다."""
    assert read_events(client, fan, "안녕") == [("token", {"text": "안녕, 반가워!"}), ("done", {"image_url": None})]


def test_photo_events(client: TestClient, fan: dict[str, str], model: MockIdolModel, service_files: Path) -> None:
    """사진을 부탁하면 안내가 먼저 오고, 마지막 이벤트의 사진 주소가 지난 대화에도 저장됩니다."""
    model.responses = [pick_tool("send_photo", scene="바닷가에서 웃는 모습"), AIMessage("짜잔!")]
    events = read_events(client, fan, "사진 보내 줘")
    assert [name for name, _ in events] == ["status", "token", "done"]
    image_url = events[-1][1]["image_url"]
    assert (service_files / image_url.removeprefix("/photos/")).exists()
    assert client.get("/me/messages?idol_number=1", headers=fan).json()[-1]["image_url"] == image_url


# ---------- 3. 다가오는 일정 ----------
def test_only_coming_schedules(client: TestClient, fan: dict[str, str], model: MockIdolModel) -> None:
    """지난 일정은 모델에 보내지 않습니다."""
    idol_store.add_schedule(1, "지난 방송", "라이브 방송", "2027-01-05T11:59")
    idol_store.add_schedule(1, "다음 방송", "라이브 방송", "2027-01-05T12:01")
    model.responses = [pick_tool("find_schedules"), AIMessage("다음 방송에서 만나!")]
    read_events(client, fan, "다음 라이브 언제야?")
    assert "다음 방송" in model.received[-1]
    assert "지난 방송" not in model.received[-1]


# ---------- 4. 저장과 다른 팬 ----------
@both_chats
def test_messages_are_private(client: TestClient, fan: dict[str, str], path: str) -> None:
    """나눈 대화는 저장되고, 다른 팬에게는 보이지 않습니다."""
    client.post(path, json={"idol_number": 1, "message": "안녕"}, headers=fan)
    messages = "/me/messages?idol_number=1"
    assert [message["content"] for message in client.get(messages, headers=fan).json()] == ["안녕", "안녕, 반가워!"]
    assert client.get(messages, headers=join(client, "other")).json() == []


# ---------- 심화 2. 하루 사진 수 ----------
def test_photo_limit(
    client: TestClient, fan: dict[str, str], model: MockIdolModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    """하루에 세 장까지 받고 네 번째에는 사진 주소가 없습니다. 다른 팬과 다음 날에는 다시 받습니다."""
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("짜잔!")]

    def ask_photo(headers: dict[str, str]) -> bool:
        """사진을 부탁하고, 받았는지 돌려줍니다."""
        return read_events(client, headers, "사진 보내 줘")[-1][1]["image_url"] is not None

    assert [ask_photo(fan) for _ in range(4)] == [True, True, True, False]
    assert ask_photo(join(client, "other"))
    monkeypatch.setattr(tools, "korea_now", lambda: "2027-01-06T00:00")
    assert ask_photo(fan)
