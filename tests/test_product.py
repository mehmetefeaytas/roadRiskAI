"""WP7: product katmanı testleri — kural eşlemesi, etiket, emerging, rapor."""

from __future__ import annotations

from pathlib import Path

from roadrisk.product import interventions


def _factor(feature: str, pct: float = 40.0, direction: str = "artırıcı") -> dict:
    return {
        "feature": feature, "label": feature, "contribution_pct": pct,
        "direction": direction, "text": f"%{pct} {feature}",
    }


class TestInterventions:
    def test_aile_eslemesi_deterministik(self) -> None:
        out = interventions.suggest([_factor("is_dark"), _factor("maxspeed_kph", 30)])
        assert [o["family"] for o in out] == ["lighting", "speed"]
        assert out[0]["title"] == "Aydınlatma denetimi"

    def test_her_oneri_rule_based_etiketli(self) -> None:
        out = interventions.suggest(
            [_factor("precipitation"), _factor("junction_degree", 20)]
        )
        assert out
        assert all(o["source"] == "rule_based" for o in out)

    def test_azaltici_faktore_onlem_yok(self) -> None:
        out = interventions.suggest([_factor("is_dark", direction="azaltıcı")])
        assert out == []

    def test_ayni_aile_tek_oneri(self) -> None:
        out = interventions.suggest(
            [_factor("precipitation"), _factor("rain", 30), _factor("snowfall", 10)]
        )
        assert len(out) == 1
        assert out[0]["family"] == "weather"

    def test_bilinmeyen_feature_atlanir(self) -> None:
        out = interventions.suggest([_factor("olmayan_feature")])
        assert out == []

    def test_tum_aileler_kurala_sahip(self) -> None:
        assert set(interventions.FACTOR_FAMILIES.values()) <= set(
            interventions.RULES
        )


class TestReportRender:
    def test_jinja_smoke(self, tmp_path: Path) -> None:
        from roadrisk.config import BBox, Config
        from roadrisk.product.report import render_report

        cfg = Config(
            region_name="Test Şehri",
            bbox=BBox(north=38, south=37, east=-122, west=-123),
            date_start="2021-01-01",
            date_end="2023-06-30",
        )
        payload = {
            "ranking": "ksi",
            "t": "2023-06-14T18:00:00+00:00",
            "items": [
                {
                    "segment_id": "s1", "ksi_score": 97, "risk_score": 44,
                    "interval": [30, 50], "hist_crash_365d": 0, "emerging": True,
                    "factors": [_factor("is_dark")],
                    "interventions": interventions.suggest([_factor("is_dark")]),
                }
            ],
        }
        out = render_report(payload, "2023-06-12", cfg, tmp_path / "b.html")
        html = out.read_text(encoding="utf-8")
        assert "Test Şehri" in html
        assert "yeni risk" in html  # emerging rozeti
        assert "kural" in html  # rule_based etiketi
        assert "Dürüstlük eki" in html


def test_sifir_gecmisli_history_onerisi_atlanir() -> None:
    """Emerging segmentte (geçmiş=0) 'Kronik nokta etüdü' önerilmemeli."""
    f = {"feature": "hist_crash_count", "label": "x", "contribution_pct": 45.0,
         "direction": "artırıcı", "value": 0, "text": "geçmişte 0 kaza"}
    assert interventions.suggest([f]) == []
    f_var = dict(f, value=7)
    out = interventions.suggest([f_var])
    assert out and out[0]["family"] == "history"
