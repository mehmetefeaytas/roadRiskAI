"""WP2: Genelleştirilmiş rota maliyeti testleri — birim doğruluk + monotonluk."""

from __future__ import annotations

import pytest

from roadrisk.config import BBox, Config, PersonaConfig, RouteCostConfig
from roadrisk.routing import cost_model


@pytest.fixture()
def cfg() -> Config:
    return Config(
        region_name="Test",
        bbox=BBox(north=37.84, south=37.70, east=-122.34, west=-122.53),
        date_start="2021-01-01",
        date_end="2023-06-30",
        route_cost=RouteCostConfig(
            value_of_time_usd_per_min=1.0,
            fuel_price_usd_per_l=2.0,
            default_fuel_l_per_100km=10.0,
        ),
        personas={
            "standard": PersonaConfig(
                lambda_crash_usd_per_km=0.5, mu_crime_usd_per_km=0.0
            ),
            "high_value": PersonaConfig(
                lambda_crash_usd_per_km=3.0,
                mu_crime_usd_per_km=6.0,
                fuel_l_per_100km=16.0,
                value_of_time_usd_per_min=1.5,
            ),
        },
    )


class TestResolvePersona:
    def test_defaults_doldurulur(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "standard")
        assert p.fuel_l_per_100km == 10.0  # route_cost varsayılanı
        assert p.value_of_time_usd_per_min == 1.0
        assert p.fuel_price_usd_per_l == 2.0

    def test_persona_override(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "high_value")
        assert p.fuel_l_per_100km == 16.0
        assert p.value_of_time_usd_per_min == 1.5

    def test_bilinmeyen_persona(self, cfg: Config) -> None:
        with pytest.raises(KeyError, match="Bilinmeyen kargo profili"):
            cost_model.resolve_persona(cfg, "yok")

    def test_negatif_lambda_reddedilir(self) -> None:
        with pytest.raises(ValueError, match="negatif olamaz"):
            cost_model.PersonaParams(
                name="x", lambda_crash_usd_per_km=-1.0, mu_crime_usd_per_km=0.0,
                fuel_l_per_100km=10.0, value_of_time_usd_per_min=1.0,
                fuel_price_usd_per_l=2.0,
            )


class TestCostBreakdown:
    def test_bilinen_girdi_beklenen_dolar(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "high_value")
        # 10 dk (600 s), 2 km, kaza=50, suç=100
        bd = cost_model.cost_breakdown(600.0, 2000.0, 50, 100, p)
        assert bd["time_usd"] == pytest.approx(15.0)     # 10 dk × 1.5
        assert bd["fuel_usd"] == pytest.approx(0.64)     # 2 km × 0.16 L/km × $2
        assert bd["crash_usd"] == pytest.approx(3.0)     # 3 × 0.5 × 2
        assert bd["crime_usd"] == pytest.approx(12.0)    # 6 × 1.0 × 2
        assert bd["total_usd"] == pytest.approx(30.64)

    def test_additivity(self, cfg: Config) -> None:
        # İki kenarın toplamı == birleşik kenar maliyeti (Dijkstra doğruluğu).
        p = cost_model.resolve_persona(cfg, "high_value")
        a = cost_model.cost_breakdown(300.0, 1000.0, 40, 70, p)
        b = cost_model.cost_breakdown(300.0, 1000.0, 40, 70, p)
        tek = cost_model.cost_breakdown(600.0, 2000.0, 40, 70, p)
        assert a["total_usd"] + b["total_usd"] == pytest.approx(tek["total_usd"])


class TestMonotonluk:
    def test_kaza_riski_artinca_maliyet_azalmaz(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "high_value")
        costs = [
            cost_model.edge_cost(60.0, 500.0, r, 30, p) for r in range(0, 101, 5)
        ]
        assert all(b >= a for a, b in zip(costs, costs[1:], strict=False))

    def test_suc_riski_artinca_maliyet_azalmaz(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "high_value")
        costs = [
            cost_model.edge_cost(60.0, 500.0, 30, c, p) for c in range(0, 101, 5)
        ]
        assert all(b >= a for a, b in zip(costs, costs[1:], strict=False))

    def test_mu_sifir_suc_etkisiz(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "standard")  # μ=0
        assert cost_model.edge_cost(60.0, 500.0, 30, 0, p) == pytest.approx(
            cost_model.edge_cost(60.0, 500.0, 30, 100, p)
        )

    def test_pozitiflik(self, cfg: Config) -> None:
        p = cost_model.resolve_persona(cfg, "standard")
        assert cost_model.edge_cost(0.0, 0.0, 0, 0, p) >= cost_model.MIN_EDGE_COST
