import pytest


@pytest.mark.parametrize("suffix", ["", "/stream"])
def test_exchange_is_saved_and_private(client, headers, suffix):
    response = client.post(f"/idols/1/messages{suffix}", headers=headers(), json={"message": "안녕!"})
    assert response.status_code == 200
    if suffix:
        assert "event: done" in response.text
    else:
        assert response.json()["reply"] == "안녕, 반가워!"
    own = client.get("/idols/1/messages", headers=headers()).json()
    assert own == [
        {"role": "user", "content": "안녕!", "photo_url": None},
        {"role": "assistant", "content": "안녕, 반가워!", "photo_url": None},
    ]
    assert client.get("/idols/1/messages", headers=headers(2)).json() == []
