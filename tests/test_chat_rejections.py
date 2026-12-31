import pytest


@pytest.mark.parametrize("suffix", ["", "/stream"])
@pytest.mark.parametrize(
    ("idol", "message", "authenticated", "status"),
    [(1, "안녕", False, 401), (999999, "안녕", True, 404), (1, "", True, 422), (1, "   ", True, 422)],
)
def test_rejected_requests_do_not_call_model(client, headers, fake_agent, suffix, idol, message, authenticated, status):
    response = client.post(
        f"/idols/{idol}/messages{suffix}", json={"message": message}, headers=headers() if authenticated else {}
    )
    assert response.status_code == status
    if status == 422:
        assert response.json() == {"detail": "메시지는 비어 있을 수 없습니다"}
    assert not fake_agent.calls
