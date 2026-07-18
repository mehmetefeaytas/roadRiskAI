"""v4 / F1: toplu rota planlama testleri.

İki katman: (1) küçük yapay grafla sıralama/annotate mantığı (ağ, model YOK);
(2) gerçek graf + model ile API ucu (yoksa atlanır).
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx
import pandas as pd
import pytest

from roadrisk.routing import batch_plan, cost_model, safe_route

_T = pd.Timestamp("2023-02-15 18:00", tz="UTC")


@dataclass
class _FakeCfg:
    lambda_risk: float


@dataclass
class _FakeSvc:
    cfg: _FakeCfg
    risk_map: dict[str, int]

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:  # noqa: ARG002
        return dict(self.risk_map)


def _line_graph(n: int) -> nx.MultiDiGraph:
    """0..n-1 düğümlü, çift yönlü kenarlı çizgi grafı (hepsi karşılıklı erişilir)."""
    g = nx.MultiDiGraph(crs="epsg:4326")
    for i in range(n):
        g.add_node(i, x=-122.40 + i * 0.01, y=37.77)
    for i in range(n - 1):
        g.add_edge(i, i + 1, 0, length=1000.0, travel_time=60.0)
        g.add_edge(i + 1, i, 0, length=1000.0, travel_time=60.0)
    return g


def _persona() -> cost_model.PersonaParams:
    return cost_model.PersonaParams(
        name="test", lambda_crash_usd_per_km=1.0, mu_crime_usd_per_km=0.0,
        fuel_l_per_100km=10.0, value_of_time_usd_per_min=0.1,
        fuel_price_usd_per_l=2.0,
    )


def _coords(g, i):
    return (g.nodes[i]["y"], g.nodes[i]["x"])  # (lat, lng)


def test_plan_batch_duraklari_sirala() -> None:
    """Karışık verilen duraklar çizgi boyunca monoton sıralanmalı."""
    g = _line_graph(5)
    svc = _FakeSvc(_FakeCfg(3.0), risk_map={})
    depot = _coords(g, 0)
    stops = [_coords(g, 4), _coords(g, 2), _coords(g, 1), _coords(g, 3)]  # karışık
    res = batch_plan.plan_batch(svc, g, depot, stops, _T, _persona())
    assert res is not None
    assert res["method"] == "nn_2opt"
    # Depo ilk (order 0, stop_index -1); duraklar monoton artan lng ile sıralı.
    order = res["ordered_stops"]
    assert order[0]["stop_index"] == -1
    lngs = [o["lng"] for o in order]
    assert lngs == sorted(lngs)  # 0→1→2→3→4 (NN+2-opt en kısa yolu bulur)
    # Bacak sayısı = ziyaret geçişleri; toplam bacak mesafelerinin toplamı.
    assert len(res["legs"]) == 4
    assert res["total"]["distance_m"] == pytest.approx(
        sum(leg["distance_m"] for leg in res["legs"]), abs=0.1
    )
    assert res["n_dijkstra"] == 5  # 5 benzersiz düğüm


def test_plan_batch_tek_durak() -> None:
    g = _line_graph(3)
    svc = _FakeSvc(_FakeCfg(3.0), risk_map={})
    res = batch_plan.plan_batch(svc, g, _coords(g, 0), [_coords(g, 2)], _T, _persona())
    assert res is not None
    assert len(res["legs"]) == 1
    leg = res["legs"][0]
    # 0→2 iki kenar (0-1-2), her biri 1000 m.
    assert leg["distance_m"] == pytest.approx(2000.0)
    assert leg["ops_usd"] >= 0
    assert leg["safety_usd"] >= 0


def test_plan_batch_annotate_bir_kez(monkeypatch) -> None:
    """annotate_risk TÜM plan için yalnız BİR kez çağrılır (n leg için değil)."""
    g = _line_graph(4)
    svc = _FakeSvc(_FakeCfg(3.0), risk_map={})
    calls = {"n": 0}
    orig = safe_route.annotate_risk

    def spy(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(safe_route, "annotate_risk", spy)
    stops = [_coords(g, 1), _coords(g, 2), _coords(g, 3)]
    batch_plan.plan_batch(svc, g, _coords(g, 0), stops, _T, _persona())
    assert calls["n"] == 1


def test_plan_batch_sinir_asimi() -> None:
    g = _line_graph(3)
    svc = _FakeSvc(_FakeCfg(3.0), risk_map={})
    stops = [_coords(g, 1), _coords(g, 2), _coords(g, 1)]  # 3 durak
    with pytest.raises(ValueError, match="En fazla"):
        # MAX_STOPS'u geçici düşür (501 gerçek durak kurmak yerine).
        import roadrisk.routing.batch_plan as bp

        old = bp.MAX_STOPS
        bp.MAX_STOPS = 2
        try:
            batch_plan.plan_batch(svc, g, _coords(g, 0), stops, _T, _persona())
        finally:
            bp.MAX_STOPS = old


# --- API ucu (gerçek graf + model; yoksa atlanır) ---------------------------

from roadrisk.models.baseline import FEATURE_META_FILE, MODEL_FILE, MODELS_DIR  # noqa: E402

_MODEL_READY = (MODELS_DIR / MODEL_FILE).exists() and (
    MODELS_DIR / FEATURE_META_FILE
).exists()


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from roadrisk.api.main import app

    with TestClient(app) as c:
        yield c


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_route_batch_api(client) -> None:
    body = {
        "depot": {"lat": 37.7793, "lng": -122.4193},
        "stops": [
            {"lat": 37.8083, "lng": -122.4156},
            {"lat": 37.7599, "lng": -122.4148},
            {"lat": 37.7946, "lng": -122.3999},
        ],
        "t": "2023-02-15T18:00:00Z",
        "persona": "high_value",
    }
    r = client.post("/route/batch", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["method"] == "nn_2opt"
    assert len(data["ordered_stops"]) == 4  # depo + 3 durak
    assert data["ordered_stops"][0]["stop_index"] == -1
    assert data["total"]["total_usd"] >= 0
    assert data["total"]["distance_m"] > 0
    # Her durak tam bir kez ziyaret edilir.
    idxs = sorted(o["stop_index"] for o in data["ordered_stops"])
    assert idxs == [-1, 0, 1, 2]


@pytest.mark.skipif(not _MODEL_READY, reason="Eğitilmiş model yok.")
def test_departure_recommendation(client) -> None:
    body = {
        "origin": {"lat": 37.7946, "lng": -122.3999},
        "dest": {"lat": 37.7599, "lng": -122.4148},
        "start_t": "2023-02-15T06:00:00Z",
        "window_h": 3, "step_h": 1,
        "persona": "high_value",
    }
    data = client.post("/route/departure_scan", json=body).json()
    assert data["recommendation"]
    # En iyi kalkış gerçekten en düşük maliyetli nokta.
    costs = [p["total_cost_usd"] for p in data["points"]]
    assert data["best_departure"]["total_cost_usd"] == min(costs)
