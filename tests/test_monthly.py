"""v4 / O1b: aylık risk trendi + hava uyarısı endpoint testleri.

Eğitilmiş model varsa çalışır (API), yoksa atlanır.
"""

from __future__ import annotations

import pytest

from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (
    MODELS_DIR / FEATURE_META_FILE
).exists()
pytestmark = pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from roadrisk.api.main import app

    with TestClient(app) as c:
        yield c


def _a_segment(client) -> str:
    seg = client.get(
        "/segments",
        params={"t": "2023-02-15T18:00:00Z", "bbox": "-122.45,37.74,-122.39,37.80"},
    ).json()
    return seg["geojson"]["features"][0]["properties"]["segment_id"]


def test_monthly_endpoint(client) -> None:
    sid = _a_segment(client)
    r = client.get(f"/risk/{sid}/monthly")
    assert r.status_code == 200
    data = r.json()
    pts = data["points"]
    assert len(pts) >= 12  # veri penceresi ≥ 12 ay
    for p in pts:
        assert 0 <= p["risk_score"] <= 100
        assert len(p["month"]) == 7  # YYYY-MM
    # Tekrarlanabilir (aynı istek → aynı seri).
    r2 = client.get(f"/risk/{sid}/monthly")
    assert r2.json()["points"] == pts


def test_monthly_404(client) -> None:
    r = client.get("/risk/yok_boyle/monthly")
    assert r.status_code == 404


def test_weather_alerts_endpoint(client) -> None:
    r = client.get("/weather/alerts", params={"t": "2023-02-15T18:00:00Z"})
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["alerts"], list)
    assert "kural" in data["note"].lower()
    assert data["mode"] == "replay"
