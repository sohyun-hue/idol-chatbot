import pytest

from tests.conftest import join


@pytest.mark.parametrize("suffix", ["", "/stream"])
def test_exchange_is_saved_and_private(client, fan, suffix):
    response = client.post(f"/chat{suffix}", headers=fan, json={"idol_number": 1, "message": "안녕!"})
    assert response.status_code == 200
    if suffix:
        assert "event: done" in response.text
    else:
        assert response.json()["answer"] == "안녕, 반가워!"
    own = client.get("/me/messages?idol_number=1", headers=fan).json()
    assert [(m["role"], m["content"], m["image_url"]) for m in own] == [
        ("user", "안녕!", None),
        ("assistant", "안녕, 반가워!", None),
    ]
    assert client.get("/me/messages?idol_number=1", headers=join(client, "other")).json() == []
