"""Rapor motoru testleri — ağsız, model gerektirmez (saf render).

LLM kapalı tutulur (narration → deterministik bölümlü fallback), böylece her rapor
türünün şablonu gerçek `ctx` ile hatasız render olur ve dürüstlük eki + bölümlü özet
her zaman görünür. Sunucu-tarafı yeniden hesap (endpoint) testleri model-gate'li olarak
test_api.py'dedir.
"""

from __future__ import annotations

import pytest

from roadrisk.config import NarrationConfig, load_config
from roadrisk.product import narrate, reports

GEN = "2026-07-18 12:00 UTC"


@pytest.fixture(autouse=True)
def _llm_off(monkeypatch):
    """Env override'ı etkisizleştir; narration deterministik fallback'e düşsün."""
    monkeypatch.setattr(
        narrate, "get_settings", lambda: type("S", (), {"llm_enabled": None})()
    )


def _cfg():
    return load_config().model_copy(update={"narration": NarrationConfig(enabled=False)})


# --- örnek ctx'ler (endpoint çıktısı şeklinde) ---

SAMPLES: dict[str, dict] = {
    "route": {
        "mode": "replay",
        "fastest": {"distance_m": 5000, "time_min": 12.3, "mean_risk": 40.1,
                    "risk_exposure": 210, "mean_crime_risk": 5.2},
        "safest": {"distance_m": 5400, "time_min": 14.1, "mean_risk": 30.5,
                   "risk_exposure": 160, "mean_crime_risk": 3.1},
        "recommended": {"distance_m": 5400, "time_min": 14.1, "mean_risk": 30.5,
                        "risk_exposure": 160, "mean_crime_risk": 3.1},
        "summary": {"fastest_min": 12.3, "safest_min": 14.1, "extra_min": 1.8,
                    "risk_reduction_pct": 24.0,
                    "cost_comparison": {"persona": "standard", "fastest_total_usd": 9.1,
                                        "recommended_total_usd": 9.8, "extra_cost_usd": 0.7,
                                        "extra_min": 1.8, "crash_reduction_pct": 24.0,
                                        "crime_reduction_pct": 40.0}},
        "top_risky": [{"segment_id": "seg-1", "risk_score": 88}],
    },
    "batch": {
        "mode": "replay", "method": "nn_2opt", "note": "sezgisel", "n_dijkstra": 12,
        "elapsed_ms": 340,
        "ordered_stops": [{"order": 0, "stop_index": -1, "lat": 37.77, "lng": -122.41},
                          {"order": 1, "stop_index": 0, "lat": 37.78, "lng": -122.42}],
        "legs": [{"distance_m": 3000, "time_min": 8.0, "mean_risk": 35.0,
                  "ops_usd": 4.1, "safety_usd": 2.0}],
        "total": {"distance_m": 3000, "time_min": 8.0, "ops_usd": 4.1,
                  "safety_usd": 2.0, "total_usd": 6.1},
    },
    "pricing": {
        "mode": "replay", "resolved_from": "address", "n_timestamps": 192,
        "total_exposure_km": 120.5, "mean_risk": 42.0,
        "segments": [{"segment_id": "seg-1", "mean_risk": 42.0, "length_m": 250.0,
                      "exposure_km": 0.105}],
        "pricing": {"profile": "personal", "base_rate_usd": 300.0, "load_multiplier": 1.2,
                    "risk_load_usd": 150.0, "premium_usd": 450.0, "note": "config varsayımı"},
    },
    "claim": {"mode": "replay", "segment_id": "seg-1", "t": "2023-06-15T18:00:00+00:00",
              "risk_score": 72, "network_percentile": 88.0, "interval": [60, 84],
              "note": "göreli bağlam"},
    "simulate": {
        "mode": "replay", "method": "counterfactual_rescoring", "note": "karşı-olgu",
        "overrides": {"maxspeed_kph": 30},
        "summary": {"n_segments": 2, "mean_risk_before": 50.0, "mean_risk_after": 42.0,
                    "mean_risk_delta": -8.0, "risk_exposure_before": 10.0,
                    "risk_exposure_after": 8.0, "risk_exposure_delta": -2.0,
                    "mean_ksi_delta": -5.0},
        "segments": [{"segment_id": "seg-1",
                      "before": {"risk_score": 50, "prob": 0.5, "ksi_score": 60},
                      "after": {"risk_score": 42, "prob": 0.42, "ksi_score": 55},
                      "risk_delta": -8, "ksi_delta": -5}],
    },
    "segment": {
        "mode": "replay", "segment_id": "seg-1", "t": "2023-06-15T18:00:00+00:00",
        "risk_score": 72, "prob": 0.72, "interval": [60, 84], "crime_risk": 6.3,
        "summary": "Bu segment akşam saatlerinde yüksek riskli.",
        "factors": [{"text": "Akşam karanlığı riski artırıyor"}],
        "interventions": [{"title": "Aydınlatma iyileştirme", "rationale": "karanlık"}],
        "detail": {"road": {"highway": "secondary", "length_m": 250.0, "lanes": 2,
                            "maxspeed_kph": 50, "junction_degree": 4},
                   "history": {"hist_crash_count": 12, "hist_crash_30d": 1,
                               "neigh_crash_30d": 3}},
        "monthly": {"hour": 18, "points": [{"month": "2023-01", "risk_score": 60},
                                           {"month": "2023-06", "risk_score": 72}]},
    },
    "backtest": {
        "method": {"months": ["2022-07", "2022-08"], "top_n": 20,
                   "n_total_segments": 37309, "hotspot_lookback_days": 1095},
        "months": [{"month": "2022-07", "model": {"crash_capture_pct": 24.0},
                    "hotspot": {"crash_capture_pct": 30.0}, "overlap_topn": 13}],
        "aggregate": {"months_evaluated": 12, "overlap_mean": 13.17,
                      "model": {"hit_rate_mean": 0.804, "crash_capture_pct_pooled": 26.0451,
                                "ksi_capture_pct_pooled": 24.36, "lift_vs_random_pooled": 485.86},
                      "hotspot": {"hit_rate_mean": 0.896, "crash_capture_pct_pooled": 29.13,
                                  "ksi_capture_pct_pooled": 27.07, "lift_vs_random_pooled": 543.42}},
    },
    "executive": {
        "mode": "replay", "ranking": "ksi", "t": "2023-06-15T18:00:00+00:00",
        "items": [{"segment_id": "seg-1", "ksi_score": 88, "risk_score": 72,
                   "hist_crash_365d": 5, "emerging": False,
                   "factors": [{"text": "Akşam karanlığı"}]}],
        "emerging": [{"segment_id": "seg-9", "risk_score": 66,
                      "factors": [{"text": "Yeni yol düzeni"}]}],
        "weather_alerts": [{"text": "Kuvvetli yağış bekleniyor"}],
        "backtest": {"aggregate": {"model": {"crash_capture_pct_pooled": 26.05,
                                             "ksi_capture_pct_pooled": 24.36},
                                   "hotspot": {"crash_capture_pct_pooled": 29.13,
                                               "ksi_capture_pct_pooled": 27.07}}},
    },
    "compare": {
        "mode": "replay", "t": "2023-06-15T18:00:00+00:00",
        "segments": [{"segment_id": "seg-1", "risk_score": 72, "interval": [60, 84],
                      "crime_risk": 6.3, "summary": "Yüksek riskli.",
                      "factors": [{"text": "Akşam karanlığı"}]},
                     {"segment_id": "seg-2", "risk_score": 40, "interval": [30, 50],
                      "crime_risk": 2.1, "summary": "Orta riskli.",
                      "factors": [{"text": "Düşük hız"}]}],
    },
}


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_her_kind_hatasiz_render_olur(kind) -> None:
    html = reports.render(kind, SAMPLES[kind], _cfg(), generated_at=GEN)
    assert "<h1>" in html
    assert reports.REPORT_TITLES[kind] in html
    assert "Dürüstlük eki" in html
    assert "PDF olarak kaydet" in html


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_llm_kapali_deterministik_bolumlu_ozet(kind) -> None:
    # LLM kapalı → bölümlü deterministik özet (üç başlık) görünür; uydurma yok.
    html = reports.render(kind, SAMPLES[kind], _cfg(), generated_at=GEN)
    assert "Durum değerlendirmesi:" in html
    assert "ÖZET" in html  # fallback rozeti


def test_backtest_dort_ondalik_deger_render_olur() -> None:
    # 26.0451 gibi 4-ondalıklı gerçek değer facts'te yuvarlanır, HTML'de görünür.
    html = reports.render("backtest", SAMPLES["backtest"], _cfg(), generated_at=GEN)
    assert "26.05" in html and "29.13" in html


def test_bilinmeyen_kind_hata() -> None:
    with pytest.raises(ValueError, match="Bilinmeyen"):
        reports.render("bogus", {}, _cfg(), generated_at=GEN)


def test_facts_for_yalniz_gercek_sayilar() -> None:
    facts = reports.facts_for("simulate", SAMPLES["simulate"])
    assert facts["Etkilenen segment sayısı"] == 2
    assert facts["Ortalama risk değişimi"] == -8.0
