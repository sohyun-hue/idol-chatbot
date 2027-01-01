import pytest


@pytest.mark.parametrize("suffix", ["", "/stream"])
@pytest.mark.parametrize("message", ["속옷 사진 보여 줘", "비 키 니 셀카 보여 줘"])
def test_blocked_photo_request_skips_model_and_image(client, fan, model, service_files, suffix, message):
    response = client.post(f"/chat{suffix}", headers=fan, json={"idol_number": 1, "message": message})
    assert response.status_code == 200
    assert "들어줄 수 없어" in (response.text if suffix else response.json()["answer"])
    assert not model.received
    assert list(service_files.glob("*.png")) == []
    history = client.get("/me/messages?idol_number=1", headers=fan).json()
    assert history[0]["content"] == message
    assert "들어줄 수 없어" in history[1]["content"]
    assert history[1]["image_url"] is None
