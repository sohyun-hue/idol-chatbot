from fastapi.testclient import TestClient


def test_luon_profile_is_available(client: TestClient) -> None:
    response = client.get("/idols/4")
    assert response.status_code == 200
    profile = response.json()
    assert profile["name"] == "루온"
    assert profile["image_url"] == "/profiles/my_idol.png"
    image = client.get(profile["image_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
