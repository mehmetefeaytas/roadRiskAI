"""K1: müdahale simülasyonu (what-if) testleri.

Eğitilmiş model artifactı varsa çalışır, yoksa atlanır (test_api ile aynı desen).
Dürüstlük: skorlar göreli (kalibre P(kaza) / KSI yüzdelik); mutlak sayı iddiası yok.
"""

from __future__ import annotations

import pandas as pd
import pytest

from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (
    MODELS_DIR / FEATURE_META_FILE
).exists()
pytestmark = pytest.mark.skipif(
    not _MODEL_READY, reason="Eğitilmiş model yok (önce `make train`)."
)


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from roadrisk.api.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def svc():
    from roadrisk.models.predict import RiskService

    return RiskService.load()


def test_override_ozellik_cercevesine_yansir(svc) -> None:
    """override → _add_road'a giren maxspeed değişir; kaza geçmişi SABİT kalır."""
    sid = svc.segments["segment_id"].iloc[0]
    ts = pd.Timestamp("2023-02-15T18:00:00Z")
    f0 = svc._feature_frame([sid], ts).iloc[0]
    f1 = svc._feature_frame([sid], ts, {sid: {"maxspeed_kph": 25}}).iloc[0]
    # Yol özniteliği override'ı yansır.
    assert float(f1["maxspeed_kph"]) == 25.0
    # Etkileşim (precip_x_speed) yeni hızdan yeniden hesaplanır.
    assert "precip_x_speed" in f1.index
    # Karşı-olgu, kaza geçmişini / komşu propagasyonunu DEĞİŞTİRMEZ (dürüst davranış).
    assert f0["hist_crash_count"] == f1["hist_crash_count"]
    assert f0["neigh_crash_30d"] == f1["neigh_crash_30d"]


def test_override_yoksa_skor_degismez(svc) -> None:
    """Aynı değeri override etmek skoru değiştirmez (idempotentlik)."""
    sid = svc.segments["segment_id"].iloc[0]
    ts = pd.Timestamp("2023-02-15T18:00:00Z")
    cur = float(svc.segments.set_index("segment_id").at[sid, "maxspeed_kph"])
    if pd.isna(cur):
        pytest.skip("Segmentin maxspeed'i tanımsız; idempotentlik testi atlanır.")
    base = svc.score([sid], ts)["risk_score"].iloc[0]
    same = svc.score([sid], ts, {sid: {"maxspeed_kph": cur}})["risk_score"].iloc[0]
    assert int(base) == int(same)


def _sample_sids(client, n=5):
    seg = client.get(
        "/segments",
        params={"t": "2023-02-15T18:00:00Z", "bbox": "-122.45,37.74,-122.39,37.80"},
    ).json()
    feats = sorted(
        seg["geojson"]["features"],
        key=lambda f: f["properties"]["risk_score"],
        reverse=True,
    )
    return {
        f["properties"]["segment_id"]: f["properties"]["risk_score"]
        for f in feats[:n]
    }


def test_simulate_before_segments_ile_parite(client) -> None:
    """/simulate 'before' skoru /segments ile birebir aynı (override'sız yol)."""
    sids = _sample_sids(client)
    body = {
        "segment_ids": list(sids),
        "t": "2023-02-15T18:00:00Z",
        "overrides": {"maxspeed_kph": 25},
    }
    r = client.post("/simulate", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["method"] == "counterfactual_rescoring"
    for seg in data["segments"]:
        assert seg["before"]["risk_score"] == sids[seg["segment_id"]]


def test_simulate_ozet_ve_durustluk(client) -> None:
    sids = _sample_sids(client)
    body = {
        "segment_ids": list(sids),
        "t": "2023-02-15T18:00:00Z",
        "overrides": {"highway": "residential", "maxspeed_kph": 25},
    }
    data = client.post("/simulate", json=body).json()
    s = data["summary"]
    assert s["n_segments"] == len(sids)
    # delta = after - before (tutarlılık).
    assert s["mean_risk_delta"] == pytest.approx(
        s["mean_risk_after"] - s["mean_risk_before"], abs=0.1
    )
    assert s["risk_exposure_delta"] == pytest.approx(
        s["risk_exposure_after"] - s["risk_exposure_before"], abs=0.01
    )
    # Dürüstlük: mutlak birim (can/kaza sayısı) iddiası YOK; göreli beyanı VAR.
    assert "mutlak" in data["note"].lower()
    assert "yüzdelik" in data["note"].lower()


def test_simulate_422_override_yoksa(client) -> None:
    sids = list(_sample_sids(client, n=1))
    r = client.post(
        "/simulate",
        json={"segment_ids": sids, "t": "2023-02-15T18:00:00Z", "overrides": {}},
    )
    assert r.status_code == 422


def test_simulate_404_bilinmeyen_segment(client) -> None:
    r = client.post(
        "/simulate",
        json={
            "segment_ids": ["yok_boyle_segment"],
            "t": "2023-02-15T18:00:00Z",
            "overrides": {"maxspeed_kph": 25},
        },
    )
    assert r.status_code == 404
