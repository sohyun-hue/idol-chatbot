"""이전 DB의 회원과 대화를 새 서버에서 읽습니다."""

import hashlib
import secrets
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.deps import get_llm, get_settings
from app.main import app
from tests.conftest import TEST_MANAGER_PASSWORD, TEST_SERVICE_KEY, MockIdolModel


def test_legacy_database_keeps_account_and_messages(service_files: Path, model: MockIdolModel) -> None:
    password = secrets.token_urlsafe(16)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    old_hash = f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"
    with sqlite3.connect(service_files / "idol.db") as connection:
        connection.executescript("""
        CREATE TABLE users (user_number INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, nickname TEXT, role TEXT);
        CREATE TABLE messages (message_number INTEGER PRIMARY KEY, user_number INTEGER, idol_number INTEGER, role TEXT, content TEXT, photo_url TEXT);
        CREATE TABLE memories (memory_number INTEGER PRIMARY KEY, user_number INTEGER, idol_number INTEGER, content TEXT);
        """)
        connection.execute("INSERT INTO users VALUES (1, ?, ?, ?, ?)", ("fan", old_hash, "팬", "fan"))
        connection.execute("INSERT INTO messages VALUES (1, 1, 1, 'user', '안녕', NULL)")
        connection.execute("INSERT INTO memories VALUES (1, 1, 1, '메모')")
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_api_key=TEST_SERVICE_KEY, manager_password=TEST_MANAGER_PASSWORD
    )
    app.dependency_overrides[get_llm] = lambda: model
    try:
        for _ in range(2):
            with TestClient(app) as client:
                login = client.post("/login", json={"login_id": "fan", "password": password})
                assert login.status_code == 200
                headers = {"Authorization": f"Bearer {login.json()['token']}", "X-API-Key": TEST_SERVICE_KEY}
                messages = client.get("/me/messages?idol_number=1", headers=headers)
                assert messages.status_code == 200
                assert messages.json()[0]["content"] == "안녕"
                assert messages.json()[0]["created_at"] == "알 수 없음"
                assert client.get("/me/memos", headers=headers).json()[0]["content"] == "메모"
    finally:
        app.dependency_overrides.clear()
