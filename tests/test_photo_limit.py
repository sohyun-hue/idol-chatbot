def test_photo_daily_limit_is_per_fan_and_day(client, headers, clock, photo_calls):
    def request(fan=1):
        response = client.post("/idols/1/messages", headers=headers(fan), json={"message": "사진 보내 줘"})
        assert response.status_code == 200
        return response.json()

    assert request()["photo_url"] == "/photos/test.png"
    assert request()["photo_url"] == "/photos/test.png"
    assert request()["photo_url"] == "/photos/test.png"
    assert len(photo_calls) == 3
    fourth = request()
    assert fourth["photo_url"] is None
    assert "세 장" in fourth["reply"]
    assert len(photo_calls) == 3
    assert request(2)["photo_url"] == "/photos/test.png"
    clock.advance_day()
    assert request()["photo_url"] == "/photos/test.png"
    assert len(photo_calls) == 5
