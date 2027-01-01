from langchain_core.messages import AIMessage

from app.agents import tools
from tests.conftest import join, pick_tool
from tests.test_chat_stream import events


def test_photo_daily_limit_is_per_fan_and_day(client, fan, model, monkeypatch, service_files):
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("짜잔!")]

    def request(headers):
        response = client.post("/chat", headers=headers, json={"idol_number": 1, "message": "사진 보내 줘"})
        assert response.status_code == 200
        return response.json()

    assert all(request(fan)["image_url"] is not None for _ in range(3))
    assert len(list(service_files.glob("*.png"))) == 3
    fourth = request(fan)
    assert fourth["image_url"] is None
    assert fourth["answer"] == "흠 넘 안 되겠다 다음에 다시 와"
    assert len(list(service_files.glob("*.png"))) == 3
    assert request(join(client, "other"))["image_url"] is not None
    monkeypatch.setattr(tools, "korea_now", lambda: "2027-01-06T00:00")
    assert request(fan)["image_url"] is not None
    assert len(list(service_files.glob("*.png"))) == 5


def test_photo_limit_stream_returns_fixed_reply(client, fan, model):
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("짜잔!")]
    for _ in range(3):
        response = client.post("/chat", headers=fan, json={"idol_number": 1, "message": "사진 보내 줘"})
        assert response.json()["image_url"] is not None
    response = client.post("/chat/stream", headers=fan, json={"idol_number": 1, "message": "사진 보내 줘"})
    assert events(response) == [
        ("token", {"text": "흠 넘 안 되겠다 다음에 다시 와"}),
        ("done", {"image_url": None}),
    ]
    history = client.get("/me/messages?idol_number=1", headers=fan).json()
    assert history[-1]["content"] == "흠 넘 안 되겠다 다음에 다시 와"
