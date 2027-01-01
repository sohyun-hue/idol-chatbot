import pytest

from tests.conftest import TEST_SERVICE_KEY


@pytest.mark.parametrize("suffix", ["", "/stream"])
@pytest.mark.parametrize(
    ("idol", "message", "authenticated", "status"),
    [(1, "안녕", False, 401), (999999, "안녕", True, 404), (1, "", True, 422), (1, "   ", True, 422)],
)
def test_rejected_requests_do_not_call_model(client, fan, model, suffix, idol, message, authenticated, status):
    response = client.post(
        f"/chat{suffix}",
        json={"idol_number": idol, "message": message},
        headers=fan if authenticated else {"X-API-Key": TEST_SERVICE_KEY},
    )
    assert response.status_code == status
    if status == 422:
        assert any(error["loc"][-1] == "message" for error in response.json()["detail"])
    assert not model.received
