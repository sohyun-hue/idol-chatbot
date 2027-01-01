from app.db import idol_store
from app.services import chat_service
from tests.conftest import join


def test_model_only_receives_memories_for_current_fan_and_idol(client, fan, monkeypatch):
    join(client, "other")
    fans = {
        row["login_id"]: row["user_number"] for row in idol_store.read_rows("SELECT user_number, login_id FROM users")
    }
    idol_store.add_memo(fans["fan"], 1, "내 메모")
    idol_store.add_memo(fans["other"], 1, "다른 팬 메모")
    idol_store.add_memo(fans["fan"], 2, "다른 아이돌 메모")
    captured = []
    original = chat_service.build_prompt

    def capture(idol, nickname, memos, asked_at):
        captured.extend(memos)
        return original(idol, nickname, memos, asked_at)

    monkeypatch.setattr(chat_service, "build_prompt", capture)
    response = client.post("/chat", headers=fan, json={"idol_number": 1, "message": "오늘 면접이야"})
    assert response.status_code == 200
    assert [item["content"] for item in captured] == ["내 메모"]
