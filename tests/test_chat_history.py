def test_history_empty_and_authentication(client, headers):
    assert client.get("/idols/1/messages", headers=headers()).json() == []
    assert client.get("/idols/1/messages").status_code == 401
    assert client.get("/idols/0/messages", headers=headers()).status_code == 422
    assert client.get("/idols/not-a-number/messages", headers=headers()).status_code == 422


def test_history_keeps_order_and_fields(client, headers):
    for message in ("첫 번째", "두 번째"):
        assert client.post("/idols/1/messages", headers=headers(), json={"message": message}).status_code == 200
    response = client.get("/idols/1/messages", headers=headers())
    assert response.status_code == 200
    assert response.json() == [
        {"role": "user", "content": "첫 번째", "photo_url": None},
        {"role": "assistant", "content": "안녕, 반가워!", "photo_url": None},
        {"role": "user", "content": "두 번째", "photo_url": None},
        {"role": "assistant", "content": "안녕, 반가워!", "photo_url": None},
    ]
