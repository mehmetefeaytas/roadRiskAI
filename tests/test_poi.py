"""WP4: POI/exposure öznitelik testleri — parite ve doldurma davranışı."""

from __future__ import annotations

import numpy as np
import pandas as pd

from roadrisk.data.exposure import _add_exposure
from roadrisk.features.poi import _SCHOOL_CAP_M, _add_poi


def _poi_table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "segment_id": ["a", "b"],
            "dist_school_m": [120.0, 900.0],
            "n_nightlife_250m": [3, 0],
            "has_signal": [1, 0],
            "lit": ["yes", "unknown"],
        }
    )


class TestAddPoi:
    def test_merge_ve_doldurma(self) -> None:
        df = pd.DataFrame({"segment_id": ["a", "b", "bilinmeyen"]})
        out = _add_poi(df, _poi_table())
        assert out.loc[0, "dist_school_m"] == 120.0
        assert out.loc[0, "lit"] == "yes"
        # Bilinmeyen segment: cap mesafesi, 0 mekân, unknown aydınlatma.
        assert out.loc[2, "dist_school_m"] == _SCHOOL_CAP_M
        assert out.loc[2, "n_nightlife_250m"] == 0
        assert out.loc[2, "lit"] == "unknown"


class TestAddExposure:
    def test_none_ise_kolon_eklenmez(self) -> None:
        df = pd.DataFrame({"segment_id": ["a"], "hour": [8], "is_weekend": [0]})
        out = _add_exposure(df, None)
        assert "est_hourly_volume" not in out.columns

    def test_saat_ve_haftasonu_eslemesi(self) -> None:
        exposure = pd.DataFrame(
            {
                "segment_id": ["a", "a"],
                "hour": [8, 8],
                "is_weekend": [0, 1],
                "est_hourly_volume": [4000.0, 1500.0],
                "source": ["pems_station", "pems_station"],
            }
        )
        df = pd.DataFrame(
            {"segment_id": ["a", "a"], "hour": [8, 8], "is_weekend": [0, 1]}
        )
        out = _add_exposure(df, exposure)
        assert out["est_hourly_volume"].tolist() == [4000.0, 1500.0]


class TestParite:
    def test_egitim_ve_serving_ayni_kolonlari_uretir(self) -> None:
        """build_table._add_context çıktı kolonları ile RiskService._add_context
        aynı POI/exposure kolonlarını üretmeli (parite sözleşmesi)."""
        poi_cols = {"dist_school_m", "n_nightlife_250m", "has_signal", "lit"}
        df = pd.DataFrame({"segment_id": ["a"], "hour": [8], "is_weekend": [0]})
        out = _add_poi(df, _poi_table())
        assert poi_cols <= set(out.columns)
        exposure = pd.DataFrame(
            {
                "segment_id": ["a"], "hour": [8], "is_weekend": [0],
                "est_hourly_volume": [100.0], "source": ["class_profile"],
            }
        )
        out2 = _add_exposure(out, exposure)
        assert "est_hourly_volume" in out2.columns
        assert not out2.isna().any().any()


class TestKsiHedef:
    def test_ksi_agirlik_aritmetigi(self) -> None:
        """_positives ksi_weighted = şiddet ağırlıkları toplamı üretmeli."""
        from roadrisk.config import BBox, Config
        from roadrisk.features.build_table import _positives

        cfg = Config(
            region_name="Test",
            bbox=BBox(north=38, south=37, east=-122, west=-123),
            date_start="2021-01-01",
            date_end="2023-06-30",
        )
        t = pd.Timestamp("2022-03-01 10:15", tz="UTC")
        matched = pd.DataFrame(
            {
                "segment_id": ["s1", "s1", "s2"],
                "crash_dt_utc": [t, t + pd.Timedelta(minutes=10), t],
                "severity": ["fatal", "pdo", "injury"],
            }
        )
        pos = _positives(matched, cfg)
        by_seg = pos.set_index("segment_id")
        assert by_seg.loc["s1", "ksi_weighted"] == 11.0  # 10 + 1
        assert by_seg.loc["s2", "ksi_weighted"] == 5.0
        assert by_seg.loc["s1", "crash_count"] == 2
        assert (pos["crash_occurred"] == 1).all()
        assert np.issubdtype(pos["ksi_weighted"].dtype, np.floating)
