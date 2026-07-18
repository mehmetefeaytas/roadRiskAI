"""v4 / S1: sigorta poliçe fiyatlama testleri.

price_policy formülü ağsız test edilir (config varsayımları). annual_exposure /
claim_context + API, eğitilmiş model varsa çalışır, yoksa atlanır.
"""

from __future__ import annotations

import pandas as pd
import pytest

from roadrisk.config import get_config
from roadrisk.models import pricing
from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (
    MODELS_DIR / FEATURE_META_FILE
).exists()


def test_price_policy_formulu() -> None:
    """prim = base_rate + risk_load · maruziyet · profil_çarpanı (ağsız)."""
    cfg = get_config()
    base = cfg.pricing.base_rate_usd
    load = cfg.pricing.risk_load_usd_per_exposure_km
    # Sıfır maruziyet → taban prim.
    zero = pricing.price_policy(0.0, cfg, "personal")
    assert zero["premium_usd"] == pytest.approx(base)
    assert zero["risk_load_usd"] == pytest.approx(0.0)
    # Ticari profil çarpanı uygulanır.
    p = pricing.price_policy(2.0, cfg, "commercial")
    mult = cfg.pricing.profiles["commercial"].load_multiplier
    assert p["premium_usd"] == pytest.approx(base + load * mult * 2.0)
    assert p["load_multiplier"] == mult
    # Dürüstlük: prim notunun aktüeryal varsayım beyanı.
    assert "varsayım" in p["note"].lower()


def test_price_policy_bilinmeyen_profil() -> None:
    cfg = get_config()
    p = pricing.price_policy(1.0, cfg, "yok_boyle")
    assert p["load_multiplier"] == 1.0  # bilinmeyen → 1.0


def test_grid_timestamps_pencere_ici() -> None:
    """Izgara zaman damgaları veri penceresi içinde ve beklenen sayıda."""
    cfg = get_config()
    stamps = pricing._grid_timestamps(cfg)
    assert len(stamps) == 4 * 2 * 24  # mevsim × gün-tipi × saat
    lo = pd.Timestamp(cfg.date_start, tz="UTC")
    hi = pd.Timestamp(cfg.date_end, tz="UTC") + pd.Timedelta(hours=23)
    assert all(lo <= s <= hi for s in stamps)


# --- Model gerektiren testler ------------------------------------------------


@pytest.fixture(scope="module")
def svc():
    if not _MODEL_READY:
        pytest.skip("Eğitilmiş model yok.")
    from roadrisk.models.predict import RiskService

    return RiskService.load()


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from roadrisk.api.main import app

    with TestClient(app) as c:
        yield c


def test_annual_exposure_tekrarlanabilir(svc) -> None:
    cfg = get_config()
    sids = svc.segments["segment_id"].head(3).tolist()
    a = pricing.annual_exposure(svc, sids, cfg)
    b = pricing.annual_exposure(svc, sids, cfg)
    assert a == b  # deterministik
    assert a["method"] == "time_weighted_grid"
    assert a["n_timestamps"] == 192
    assert len(a["segments"]) == 3
    # Maruziyet = Σ (mean_risk/100)·km ile tutarlı.
    manual = sum(s["exposure_km"] for s in a["segments"])
    assert a["total_exposure_km"] == pytest.approx(manual, abs=0.01)


def test_claim_context_persentil(svc) -> None:
    sid = svc.segments["segment_id"].iloc[0]
    ts = pd.Timestamp("2023-02-15T18:00:00Z")
    ctx = pricing.claim_context(svc, sid, ts)
    assert 0 <= ctx["risk_score"] <= 100
    assert 0 <= ctx["network_percentile"] <= 100
    assert "persentil" in ctx["note"].lower()


def test_claim_context_bilinmeyen_segment(svc) -> None:
    with pytest.raises(KeyError):
        pricing.claim_context(svc, "yok_boyle", pd.Timestamp("2023-02-15T18:00:00Z"))


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_pricing_exposure_api_segment_ids(client) -> None:
    seg = client.get(
        "/segments",
        params={"t": "2023-02-15T18:00:00Z", "bbox": "-122.45,37.74,-122.39,37.80"},
    ).json()
    sids = [f["properties"]["segment_id"] for f in seg["geojson"]["features"][:3]]
    r = client.post(
        "/pricing/exposure",
        json={"t": "2023-02-15T18:00:00Z", "profile": "commercial", "segment_ids": sids},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["resolved_from"] == "segment_ids"
    assert data["method"] == "time_weighted_grid"
    assert data["pricing"]["premium_usd"] >= data["pricing"]["base_rate_usd"]
    assert data["pricing"]["profile"] == "commercial"


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_pricing_exposure_api_address(client) -> None:
    r = client.post(
        "/pricing/exposure",
        json={"t": "2023-02-15T18:00:00Z", "address": {"lat": 37.7793, "lng": -122.4193}},
    )
    assert r.status_code == 200
    assert r.json()["resolved_from"] == "address"
    assert len(r.json()["segments"]) == 1


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_pricing_exposure_api_bos_istek_422(client) -> None:
    r = client.post("/pricing/exposure", json={"t": "2023-02-15T18:00:00Z"})
    assert r.status_code == 422


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_pricing_claim_api(client) -> None:
    r = client.post(
        "/pricing/claim",
        json={"t": "2023-02-15T18:00:00Z", "address": {"lat": 37.7793, "lng": -122.4193}},
    )
    assert r.status_code == 200
    data = r.json()
    assert 0 <= data["network_percentile"] <= 100
    assert 0 <= data["risk_score"] <= 100
