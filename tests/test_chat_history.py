from tests.conftest import TEST_SERVICE_KEY


def test_history_empty_and_authentication(client, fan):
    assert client.get("/me/messages?idol_number=1", headers=fan).json() == []
    assert client.get("/me/messages?idol_number=1", headers={"X-API-Key": TEST_SERVICE_KEY}).status_code == 401
    assert client.get("/me/messages?idol_number=0", headers=fan).status_code == 404
    assert client.get("/me/messages?idol_number=not-a-number", headers=fan).status_code == 422


def test_history_keeps_order_and_fields(client, fan):
    for message in ("첫 번째", "두 번째"):
        assert client.post("/chat", headers=fan, json={"idol_number": 1, "message": message}).status_code == 200
    response = client.get("/me/messages?idol_number=1", headers=fan)
    assert response.status_code == 200
    entries = response.json()
    assert [(m["role"], m["content"], m["image_url"]) for m in entries] == [
        ("user", "첫 번째", None),
        ("assistant", "안녕, 반가워!", None),
        ("user", "두 번째", None),
        ("assistant", "안녕, 반가워!", None),
    ]
    assert all(m["created_at"] for m in entries)
