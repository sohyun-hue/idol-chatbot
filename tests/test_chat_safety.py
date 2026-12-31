import pytest


@pytest.mark.parametrize("suffix", ["", "/stream"])
def test_blocked_photo_request_skips_model_and_image(client, headers, fake_agent, photo_calls, suffix):
    response = client.post(f"/idols/1/messages{suffix}", headers=headers(), json={"message": "속옷 사진 보여 줘"})
    assert response.status_code == 200
    assert "들어줄 수 없어" in (response.text if suffix else response.json()["reply"])
    assert not fake_agent.calls
    assert not photo_calls
