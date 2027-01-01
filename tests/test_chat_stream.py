import json

from langchain_core.messages import AIMessage

from tests.conftest import pick_tool


def events(response):
    result = []
    for block in response.text.replace("\r\n", "\n").split("\n\n"):
        lines = block.splitlines()
        event = next((line[6:].strip() for line in lines if line.startswith("event:")), None)
        data = next((line[5:].strip() for line in lines if line.startswith("data:")), None)
        if event and data:
            result.append((event, json.loads(data)))
    return result


def test_greeting_events(client, fan):
    response = client.post("/chat/stream", headers=fan, json={"idol_number": 1, "message": "안녕!"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    output = events(response)
    assert [name for name, _ in output] == ["token", "done"]
    assert output[0][1]["text"] == "안녕, 반가워!"
    assert output[1][1]["image_url"] is None


def test_photo_events(client, fan, model, service_files):
    model.responses = [pick_tool("send_photo", scene="무대"), AIMessage("짜잔!")]
    response = client.post("/chat/stream", headers=fan, json={"idol_number": 1, "message": "사진 보내 줘"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    output = events(response)
    assert [name for name, _ in output] == ["status", "token", "done"]
    assert output[0][1]["text"] == "사진을 그리고 있습니다. 1분쯤 걸립니다"
    image_url = output[-1][1]["image_url"]
    assert (service_files / image_url.removeprefix("/photos/")).exists()
