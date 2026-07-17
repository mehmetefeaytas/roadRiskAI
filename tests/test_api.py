"""Faz 6: API entegrasyon testleri (model artifactı varsa çalışır, yoksa atlanır)."""

from __future__ import annotations

import pytest

from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (MODELS_DIR / FEATURE_META_FILE).exists()
pytestmark = pytest.mark.skipif(
    not _MODEL_READY, reason="Eğitilmiş model yok (önce `make train`)."
)


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from roadrisk.api.main import app

    with TestClient(app) as c:
        yield c


def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["n_segments"] > 0
    assert "replay" in body["note"].lower()


def test_segments_bbox(client) -> None:
    r = client.get(
        "/segments",
        params={"t": "2023-02-15T18:00:00Z", "bbox": "-122.42,37.77,-122.40,37.79"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] > 0
    feats = body["geojson"]["features"]
    for f in feats[:20]:
        assert 0 <= f["properties"]["risk_score"] <= 100


def test_risk_explanation(client) -> None:
    seg = client.get(
        "/segments",
        params={"t": "2023-02-15T18:00:00Z", "bbox": "-122.42,37.77,-122.40,37.79"},
    ).json()
    top = max(seg["geojson"]["features"], key=lambda f: f["properties"]["risk_score"])
    sid = top["properties"]["segment_id"]
    r = client.get(f"/risk/{sid}", params={"t": "2023-02-15T18:00:00Z"})
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["risk_score"] <= 100
    assert len(body["factors"]) == 3
    assert body["summary"]


def test_risk_404_for_unknown_segment(client) -> None:
    r = client.get("/risk/does_not_exist", params={"t": "2023-02-15T18:00:00Z"})
    assert r.status_code == 404


def test_route(client) -> None:
    r = client.post(
        "/route",
        json={
            "origin": {"lat": 37.7793, "lng": -122.4193},
            "dest": {"lat": 37.8083, "lng": -122.4156},
            "t": "2023-02-15T18:00:00Z",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["summary"]["risk_reduction_pct"] >= 0
    assert len(body["fastest"]["coordinates"]) > 1
    assert len(body["safest"]["coordinates"]) > 1
