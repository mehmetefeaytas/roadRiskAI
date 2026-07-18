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


def test_resolve_time_modlari(client) -> None:
    """Geçmiş → replay; gelecek 48s içi → forecast; ötesi kelepçelenir."""
    import pandas as pd

    from roadrisk.api.main import _r, _resolve_time

    r = _r(None)  # birincil bölge (çoklu-bölge imzası)
    ts, mode = _resolve_time(pd.Timestamp("2023-02-15T18:00:00Z").to_pydatetime(), r)
    assert mode == "replay"

    now = pd.Timestamp.now(tz="UTC").floor("h")
    ts, mode = _resolve_time((now + pd.Timedelta(hours=24)).to_pydatetime(), r)
    assert mode == "forecast"
    assert ts == now + pd.Timedelta(hours=24)

    # Veri penceresi ile bugün arasındaki boşluk → pencere sonuna replay.
    ts, mode = _resolve_time(pd.Timestamp("2024-06-01T00:00:00Z").to_pydatetime(), r)
    assert mode == "replay"

    # +48s ötesi → son tahmin saatine kelepçe.
    ts, mode = _resolve_time((now + pd.Timedelta(hours=90)).to_pydatetime(), r)
    assert mode == "forecast"
    assert ts == now + pd.Timedelta(hours=48)


def test_segments_mode_alani(client) -> None:
    r = client.get("/segments", params={"t": "2023-02-15T18:00:00Z",
                                        "bbox": "-122.42,37.78,-122.41,37.785"})
    assert r.status_code == 200
    assert r.json()["mode"] == "replay"


def test_departure_scan(client) -> None:
    body = {
        "origin": {"lat": 37.7946, "lng": -122.3999},
        "dest": {"lat": 37.7599, "lng": -122.4148},
        "start_t": "2023-02-15T06:00:00Z",
        "window_h": 2, "step_h": 1,
        "persona": "high_value",
    }
    r = client.post("/route/departure_scan", json=body)
    assert r.status_code == 200
    data = r.json()
    assert len(data["points"]) == 3
    assert data["objective"] == "total_cost_usd"
    costs = [p["total_cost_usd"] for p in data["points"]]
    assert all(c is not None for c in costs)
    assert data["best_departure"]["total_cost_usd"] == min(costs)


def test_narrate_fallback_when_llm_off(client) -> None:
    # Varsayılan: narration kapalı → deterministik fallback, yeni sayı yok.
    r = client.post("/narrate", json={"kind": "simulate", "facts": {"risk": 71.4}})
    assert r.status_code == 200
    d = r.json()
    assert d["source"] == "deterministic" and d["fallback"] is True
    assert "71.4" in d["text"]


def test_narrate_success_uses_model_name(client, monkeypatch) -> None:
    from roadrisk.api import main as main_mod

    monkeypatch.setattr(
        main_mod.narrate_mod, "narrate", lambda kind, facts: "20 segment tarandı."
    )
    r = client.post("/narrate", json={"kind": "report", "facts": {"n": 20}})
    assert r.status_code == 200
    d = r.json()
    assert d["fallback"] is False and d["source"].startswith("qwen")
    assert "NARRATION" in d["note"]


# --- v6: istek-üzerine rapor motoru (render + arşiv + open) ---

def test_report_render_backtest_html(client) -> None:
    r = client.post("/report/render", json={"kind": "backtest", "params": {}})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Backtest Doğrulama Raporu" in r.text
    assert "Dürüstlük eki" in r.text


def test_report_render_bilinmeyen_kind_422(client) -> None:
    r = client.post("/report/render", json={"kind": "bogus", "params": {}})
    assert r.status_code == 422


def test_report_render_gecersiz_params_422(client) -> None:
    # simulate zorunlu alanları eksik → 422 (compute katmanı reddeder).
    r = client.post("/report/render", json={"kind": "simulate", "params": {}})
    assert r.status_code == 422


def test_report_list_and_open(client) -> None:
    # Önce bir rapor üret, sonra arşivde görünmeli ve açılabilmeli.
    client.post("/report/render", json={"kind": "backtest", "params": {}})
    lst = client.get("/report/list")
    assert lst.status_code == 200
    items = lst.json()
    assert items and any(it["kind"] == "backtest" for it in items)
    name = items[0]["name"]
    opened = client.get(f"/report/open/{name}")
    assert opened.status_code == 200
    assert opened.headers["content-type"].startswith("text/html")


def test_report_open_traversal_reddi(client) -> None:
    r = client.get("/report/open/..%2f..%2fbacktest.json")
    assert r.status_code in (400, 404)
