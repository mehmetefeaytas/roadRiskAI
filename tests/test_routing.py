"""Faz 7: güvenli rota motoru testleri.

İki katman:
    * Küçük yapay grafla ağırlık/rota mantığı (ağ, model, disk YOK).
    * Gerçek grafla uçtan uca ``compute_routes`` (yerel graphml + model; ağ YOK).
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx
import pandas as pd
import pytest

from roadrisk.routing import cost_model
from roadrisk.routing.safe_route import _blend_weight, annotate_risk, compute_routes


@dataclass
class _FakeCfg:
    lambda_risk: float


@dataclass
class _FakeSvc:
    """``compute_routes`` için minimal risk servisi taklidi."""

    cfg: _FakeCfg
    risk_map: dict[str, int]

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:  # noqa: ARG002
        return dict(self.risk_map)


def _diamond_graph() -> nx.MultiDiGraph:
    """0→3 arası iki yol: 0-1-3 (hızlı+riskli), 0-2-3 (yavaş+güvenli)."""
    g = nx.MultiDiGraph(crs="epsg:4326")
    coords = {
        0: (-122.40, 37.770),
        1: (-122.39, 37.780),
        2: (-122.41, 37.780),
        3: (-122.40, 37.790),
    }
    for n, (x, y) in coords.items():
        g.add_node(n, x=x, y=y)
    # Hızlı ama riskli kol.
    g.add_edge(0, 1, 0, length=1000.0, travel_time=60.0)
    g.add_edge(1, 3, 0, length=1000.0, travel_time=60.0)
    # Yavaş ama güvenli kol.
    g.add_edge(0, 2, 0, length=1000.0, travel_time=90.0)
    g.add_edge(2, 3, 0, length=1000.0, travel_time=90.0)
    return g


_RISK_MAP = {
    "0_1_0": 80,
    "1_3_0": 80,
    "0_2_0": 5,
    "2_3_0": 5,
}

_T = pd.Timestamp("2023-02-15 18:00", tz="UTC")


def test_blend_weight_monotonic_in_risk() -> None:
    """lambda>0 için risk arttıkça harman ağırlığı monoton artar."""
    lam = 3.0
    ws = [_blend_weight(60.0, r, lam) for r in (0, 20, 50, 80, 100)]
    assert all(a < b for a, b in zip(ws, ws[1:], strict=False))
    # lambda=0 iken risk etkisiz: ağırlık = travel_time.
    assert _blend_weight(60.0, 100, 0.0) == pytest.approx(60.0)


def test_annotate_sets_weights() -> None:
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    annotate_risk(g, svc, _T)
    d_fast = g[0][1][0]
    d_safe = g[0][2][0]
    assert d_fast["risk_score"] == 80
    assert d_fast["w_fast"] == pytest.approx(60.0)
    # w_safe = travel_time * (1 + lam*risk/100) = 60 * (1 + 3*0.8) = 204.
    assert d_fast["w_safe"] == pytest.approx(204.0)
    # Düşük riskli kol daha az cezalanır.
    assert d_safe["w_safe"] < d_fast["w_safe"]


def test_safest_reduces_risk_exposure() -> None:
    """En güvenli rotanın risk_exposure'ı en hızlınınkinden küçük olmalı."""
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    routes = compute_routes(svc, g, (37.770, -122.40), (37.790, -122.40), _T)
    assert routes is not None
    assert routes["safest"]["risk_exposure"] <= routes["fastest"]["risk_exposure"]
    # Hızlı rota riskli kolu, güvenli rota güvenli kolu seçmeli.
    assert routes["fastest"]["risk_exposure"] == pytest.approx(160000.0)
    assert routes["safest"]["risk_exposure"] == pytest.approx(10000.0)
    assert routes["summary"]["risk_reduction_pct"] > 0
    # Güvenli rota daha uzun sürer.
    assert routes["summary"]["extra_min"] > 0


def test_lambda_zero_safest_equals_fastest() -> None:
    """lambda=0'da w_safe==w_fast → güvenli rota = hızlı rota."""
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    routes = compute_routes(svc, g, (37.770, -122.40), (37.790, -122.40), _T, lam=0.0)
    assert routes is not None
    assert routes["safest"]["risk_exposure"] == pytest.approx(
        routes["fastest"]["risk_exposure"]
    )
    assert routes["safest"]["time_min"] == pytest.approx(routes["fastest"]["time_min"])
    assert routes["summary"]["risk_reduction_pct"] == pytest.approx(0.0)


def test_no_path_returns_none() -> None:
    """Ulaşılamayan hedef için None dönmeli."""
    g = _diamond_graph()
    g.add_node(99, x=-122.30, y=37.70)  # bağlantısız düğüm
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    routes = compute_routes(svc, g, (37.770, -122.40), (37.70, -122.30), _T)
    assert routes is None


# --- Persona (genelleştirilmiş USD maliyeti) ---------------------------------


@dataclass
class _FakeCrime:
    """CrimeIndex taklidi: sabit segment→suç riski."""

    crime_map: dict[str, int]

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:  # noqa: ARG002
        return dict(self.crime_map)


def _persona(mu: float, lam: float = 0.0) -> cost_model.PersonaParams:
    return cost_model.PersonaParams(
        name="test", lambda_crash_usd_per_km=lam, mu_crime_usd_per_km=mu,
        fuel_l_per_100km=10.0, value_of_time_usd_per_min=0.1,
        fuel_price_usd_per_l=2.0,
    )


# Hızlı kol suç bölgesinden geçiyor; yavaş kol temiz.
_CRIME_MAP = {"0_1_0": 95, "1_3_0": 95, "0_2_0": 5, "2_3_0": 5}


def test_persona_yuksek_mu_suc_bolgesinden_kacinir() -> None:
    """μ yüksekken önerilen rota suç koridorundan sapmalı (ana kullanım)."""
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=dict.fromkeys(_RISK_MAP, 0))
    crime = _FakeCrime(_CRIME_MAP)
    routes = compute_routes(
        svc, g, (37.770, -122.40), (37.790, -122.40), _T,
        crime=crime, persona=_persona(mu=6.0),
    )
    assert routes is not None
    rec = routes["recommended"]
    # Önerilen rota temiz koldan gitmeli: crime_exposure küçük.
    assert rec["crime_exposure"] < routes["fastest"]["crime_exposure"]
    cc = routes["summary"]["cost_comparison"]
    assert cc["crime_reduction_pct"] > 80
    assert cc["recommended_total_usd"] >= 0
    # Maliyet dökümü bileşenleri toplamı total ile tutarlı.
    costs = rec["costs"]
    assert costs["total_usd"] == pytest.approx(
        costs["time_usd"] + costs["fuel_usd"] + costs["crash_usd"] + costs["crime_usd"],
        abs=0.05,
    )


def test_persona_mu_sifir_onerilen_hizliya_esit() -> None:
    """λ=μ=0 ve zaman-baskın maliyet → önerilen rota en hızlıyla aynı."""
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    crime = _FakeCrime(_CRIME_MAP)
    routes = compute_routes(
        svc, g, (37.770, -122.40), (37.790, -122.40), _T,
        crime=crime, persona=_persona(mu=0.0, lam=0.0),
    )
    assert routes is not None
    assert routes["recommended"]["time_min"] == pytest.approx(
        routes["fastest"]["time_min"]
    )


def test_persona_yoksa_v02_yaniti() -> None:
    """Persona verilmezse yanıt eski şekildedir (geri uyumluluk)."""
    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    routes = compute_routes(svc, g, (37.770, -122.40), (37.790, -122.40), _T)
    assert routes is not None
    assert "recommended" not in routes
    assert "cost_comparison" not in routes["summary"]
    assert routes["fastest"].get("costs") is None


# --- Gerçek graf + model ile uçtan uca (ağ YOK) -----------------------------


@pytest.fixture(scope="module")
def real_service_and_graph():
    """Yerel graphml + modeli yükler; yoksa testi atlar."""
    from roadrisk.config import get_config
    from roadrisk.data import roads
    from roadrisk.models.predict import RiskService

    cfg = get_config()
    graph_path = cfg.paths.resolved("interim") / roads.ROAD_GRAPH_FILE
    if not graph_path.exists():
        pytest.skip(f"Yerel graf yok: {graph_path}")
    try:
        svc = RiskService.load(cfg)
    except Exception as exc:  # noqa: BLE001 - model/tablo yoksa testi atla
        pytest.skip(f"RiskService yüklenemedi: {exc}")
    graph = roads.load_graph(cfg)
    return svc, graph


def test_compute_routes_real_graph(real_service_and_graph) -> None:
    svc, graph = real_service_and_graph
    origin = (37.7749, -122.4194)  # City Hall civarı
    dest = (37.8083, -122.4156)  # Fisherman's Wharf civarı
    t = pd.Timestamp("2023-02-15 18:00", tz="UTC")

    routes = compute_routes(svc, graph, origin, dest, t)
    assert routes is not None
    for key in ("fastest", "safest"):
        r = routes[key]
        assert len(r["coordinates"]) >= 2
        assert all(len(c) == 2 for c in r["coordinates"])
        assert r["distance_m"] > 0
        assert r["time_min"] > 0
        assert 0 <= r["mean_risk"] <= 100
        assert r["risk_exposure"] >= 0
    assert routes["summary"]["risk_reduction_pct"] >= 0
    # En güvenli rota, riske en az maruz kalan olmalı.
    assert routes["safest"]["risk_exposure"] <= routes["fastest"]["risk_exposure"]


def test_pareto_cephe_monotonlugu_ve_domine_eleme() -> None:
    """α arttıkça güvenlik maliyeti artmamalı; domine yol cepheye girmemeli."""
    from roadrisk.routing.safe_route import pareto_routes

    g = _diamond_graph()
    svc = _FakeSvc(cfg=_FakeCfg(lambda_risk=3.0), risk_map=_RISK_MAP)
    crime = _FakeCrime(_CRIME_MAP)
    persona = _persona(mu=6.0, lam=3.0)
    res = pareto_routes(
        svc, g, (37.770, -122.40), (37.790, -122.40), _T,
        persona=persona, crime=crime,
    )
    assert res is not None
    alts = res["alternatives"]
    assert 1 <= len(alts) <= 2  # elmas grafda en çok 2 tekil yol
    # Cephe ops'a göre sıralı; güvenlik ters yönde monoton (Pareto tanımı).
    for a, b in zip(alts, alts[1:], strict=False):
        assert a["ops_usd"] <= b["ops_usd"]
        assert a["safety_usd"] >= b["safety_usd"]
    # Domine eleme: hiçbir alternatif bir diğerine iki eksende de kaybetmez.
    for a in alts:
        for b in alts:
            if a is b:
                continue
            assert not (b["ops_usd"] <= a["ops_usd"]
                        and b["safety_usd"] <= a["safety_usd"]
                        and (b["ops_usd"] < a["ops_usd"]
                             or b["safety_usd"] < a["safety_usd"]))
    assert 0 <= res["recommended_index"] < len(alts)
    assert res["method"] == "weighted_sum_scan"
