"""배포에 필요한 인증과 데이터 보존을 확인합니다."""

import os
import secrets
from pathlib import Path

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.agents import image_maker
from app.core.config import Settings
from app.core.deps import get_llm, get_settings
from app.db import idol_store, user_store
from app.main import app
from app.services import auth_service
from tests.conftest import TEST_MANAGER_PASSWORD, TEST_SERVICE_KEY, MockIdolModel, pick_tool

ORIGINAL_MAKE_IMAGE = image_maker.make_image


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


def test_previous_manager_password_after_startup(service_files: Path, model: MockIdolModel) -> None:
    old_password = os.environ.get("LEGACY_MANAGER_PASSWORD") or dotenv_values(".env").get("LEGACY_MANAGER_PASSWORD")
    if not old_password:
        pytest.fail("LEGACY_MANAGER_PASSWORD를 환경 변수 또는 .env에 설정해 주세요.", pytrace=False)
    idol_store.prepare_database()
    user_store.add_user(
        "manager", auth_service.hash_password(old_password, secrets.token_bytes(16)), "매니저", "manager"
    )
    old_token = auth_service.login("manager", old_password)
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_api_key=TEST_SERVICE_KEY, manager_password=TEST_MANAGER_PASSWORD
    )
    app.dependency_overrides[get_llm] = lambda: model
    try:
        with TestClient(app) as restarted:
            old_response = restarted.post("/login", json={"login_id": "manager", "password": old_password})
            new_response = restarted.post("/login", json={"login_id": "manager", "password": TEST_MANAGER_PASSWORD})
            assert old_response.status_code == 401
            assert new_response.status_code == 200
            assert auth_service.find_user(old_token or "") is None
    finally:
        app.dependency_overrides.clear()


def test_account_and_chat_survive_app_restart(service_files: Path, model: MockIdolModel) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_api_key=TEST_SERVICE_KEY, manager_password=TEST_MANAGER_PASSWORD
    )
    app.dependency_overrides[get_llm] = lambda: model
    password = secrets.token_urlsafe(32)
    account = {"login_id": "restart-fan", "password": password}
    try:
        with TestClient(app) as first:
            assert first.post("/signup", json={**account, "nickname": "팬"}).status_code == 200
            token = first.post("/login", json=account).json()["token"]
            headers = {"Authorization": f"Bearer {token}", "X-API-Key": TEST_SERVICE_KEY}
            assert first.post("/chat", headers=headers, json={"idol_number": 1, "message": "안녕"}).status_code == 200
        with TestClient(app) as second:
            login = second.post("/login", json=account)
            assert login.status_code == 200
            headers["Authorization"] = f"Bearer {login.json()['token']}"
            history = second.get("/me/messages?idol_number=1", headers=headers)
            assert history.status_code == 200
            assert [message["content"] for message in history.json()] == ["안녕", "안녕, 반가워!"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["/chat", "/chat/stream"])
def test_missing_codex_command_returns_reply(
    client: TestClient, fan: dict[str, str], model: MockIdolModel, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    monkeypatch.setattr(image_maker, "make_image", ORIGINAL_MAKE_IMAGE)
    monkeypatch.setattr(image_maker.shutil, "which", lambda command: None)
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("다음에 보내 줄게!")]
    response = client.post(path, headers=fan, json={"idol_number": 1, "message": "사진 보내 줘"})
    assert response.status_code == 200
    if path == "/chat":
        assert response.json()["answer"]
        assert response.json()["image_url"] is None
    else:
        assert "event: done" in response.text
        assert '"image_url": null' in response.text
    assert idol_store.read_rows("SELECT * FROM photos") == []
