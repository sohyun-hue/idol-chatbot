"""배포에 필요한 인증과 데이터 보존을 확인합니다."""

import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agents import image_maker
from app.core.config import Settings
from app.core.deps import get_settings
from app.db import idol_store
from app.main import app
from app.services import auth_service
from tests.conftest import TEST_MANAGER_PASSWORD, MockIdolModel, pick_tool


@pytest.mark.parametrize("path", ["/chat", "/chat/stream"])
def test_chat_without_service_key(client: TestClient, fan: dict[str, str], model: MockIdolModel, path: str) -> None:
    headers = {"Authorization": fan["Authorization"]}
    before = len(model.received)
    response = client.post(path, headers=headers, json={"idol_number": 1, "message": "안녕"})
    assert response.status_code == 401
    assert len(model.received) == before


def test_manager_and_history_need_service_key(client: TestClient, fan: dict[str, str]) -> None:
    manager = client.post("/login", json={"login_id": "manager", "password": TEST_MANAGER_PASSWORD}).json()
    headers = {"Authorization": f"Bearer {manager['token']}"}
    request = {"idol_number": 1, "title": "방송", "kind": "라이브 방송", "starts_at": "2027-03-01T12:00"}
    assert client.post("/manager/schedules", headers=headers, json=request).status_code == 401
    assert client.get("/me/messages?idol_number=1", headers={"Authorization": fan["Authorization"]}).status_code == 401
    assert client.post("/manager/schedules", headers=fan, json=request).status_code == 403


def test_manager_password_change_revokes_session(client: TestClient) -> None:
    token = client.post("/login", json={"login_id": "manager", "password": TEST_MANAGER_PASSWORD}).json()["token"]
    new_password = secrets.token_urlsafe(32)
    auth_service.ensure_manager(new_password)
    assert auth_service.login("manager", TEST_MANAGER_PASSWORD) is None
    assert auth_service.login("manager", new_password) is not None
    assert auth_service.find_user(token) is None


def test_health_and_version_public(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert set(client.get("/version").json()) == {"git_sha", "deployed_at"}


def test_data_survives_reinitialization(client: TestClient, fan: dict[str, str]) -> None:
    assert client.post("/chat", headers=fan, json={"idol_number": 1, "message": "안녕"}).status_code == 200
    idol_store.prepare_database()
    auth_service.ensure_manager(TEST_MANAGER_PASSWORD)
    assert len(client.get("/me/messages?idol_number=1", headers=fan).json()) == 2
    assert client.get("/me", headers=fan).status_code == 200


def test_no_codex_returns_without_photo(
    client: TestClient, fan: dict[str, str], model: MockIdolModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(*args: object, **kwargs: object) -> None:
        raise image_maker.ImageError("codex 명령을 찾지 못했습니다.")

    monkeypatch.setattr(image_maker, "make_image", unavailable)
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("다음에 보내 줄게!")]
    response = client.post("/chat", headers=fan, json={"idol_number": 1, "message": "사진 보내 줘"})
    assert response.status_code == 200
    assert response.json()["image_url"] is None


def test_missing_required_settings_stop_startup(service_files: Path) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_api_key=None, manager_password=None, _env_file=None
    )
    try:
        with pytest.raises(RuntimeError, match="SERVICE_API_KEY"), TestClient(app):
            pass
    finally:
        app.dependency_overrides.clear()
