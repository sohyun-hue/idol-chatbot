import json


def events(response):
    result = []
    for block in response.text.replace("\r\n", "\n").split("\n\n"):
        lines = block.splitlines()
        event = next((line[6:].strip() for line in lines if line.startswith("event:")), None)
        data = next((line[5:].strip() for line in lines if line.startswith("data:")), None)
        if event and data:
            result.append((event, json.loads(data)))
    return result


def test_greeting_events(client, headers):
    response = client.post("/idols/1/messages/stream", headers=headers(), json={"message": "안녕!"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    output = events(response)
    assert [name for name, _ in output] == ["text", "done"]
    assert output[0][1]["content"] == "안녕, 반가워!"
    assert output[1][1]["photo_url"] is None


def test_photo_events(client, headers, photo_calls):
    response = client.post("/idols/1/messages/stream", headers=headers(), json={"message": "사진 보내 줘"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    output = events(response)
    assert [name for name, _ in output] == ["status", "text", "done"]
    assert output[0][1]["message"] == "사진을 그리고 있습니다"
    assert output[-1][1]["photo_url"] == "/photos/test.png"
    assert len(photo_calls) == 1
