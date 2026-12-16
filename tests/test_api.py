from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from anomaly_api.main import APP_VERSION, app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version_reports_the_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_SHA", "abc1234")
    response = client.get("/version")
    assert response.json() == {"version": APP_VERSION, "commit": "abc1234"}


def test_version_without_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIT_SHA", raising=False)
    assert client.get("/version").json()["commit"] == "unknown"


def test_detect_anomalies() -> None:
    payload = {"values": [10, 11, 9, 10, 12, 10, 11, 95, 10, 9], "method": "mad"}
    response = client.post("/v1/anomalies", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "mad"
    assert body["threshold"] == 3.5
    assert body["count"] == 1
    assert body["anomalies"][0]["index"] == 7


def test_custom_threshold_is_echoed() -> None:
    response = client.post("/v1/anomalies", json={"values": [1, 2, 3], "threshold": 1.5})
    assert response.json()["threshold"] == 1.5


@pytest.mark.parametrize(
    "payload",
    [
        {"values": [1]},  # too short
        {"values": [1, 2], "method": "nope"},  # unknown method
        {"values": [1, 2], "threshold": -1},  # threshold must be > 0
        {"values": "not a list"},
    ],
)
def test_invalid_payloads_return_422(payload: dict[str, object]) -> None:
    assert client.post("/v1/anomalies", json=payload).status_code == 422


def test_non_finite_values_return_422() -> None:
    # JSON has no NaN, but Python's encoder emits it and Pydantic accepts it by default:
    # the detector must still refuse it.
    response = client.post(
        "/v1/anomalies",
        content='{"values": [1, NaN, 3]}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert "finite" in response.text
