"""WP1: Suç katmanı testleri — temizlik, bant eşleme, kernel, percentile."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from roadrisk.config import BBox, Config, CrimeConfig
from roadrisk.data import crime as crime_mod
from roadrisk.features import crime_index


@pytest.fixture()
def cfg() -> Config:
    return Config(
        region_name="Test",
        bbox=BBox(north=37.84, south=37.70, east=-122.34, west=-122.53),
        date_start="2021-01-01",
        date_end="2023-06-30",
        crime=CrimeConfig(
            category_weights={"Robbery": 1.0, "Assault": 0.8, "Larceny Theft": 0.2}
        ),
    )


def _raw_rows() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "incident_datetime": [
                "2022-05-10T23:30:00",  # salı gecesi
                "2022-05-14T02:00:00",  # cumartesi gecesi
                "2022-05-10T12:00:00",
                "2022-05-10T12:00:00",
                "2020-01-01T12:00:00",  # aralık dışı
            ],
            "incident_category": [
                "Robbery", "Assault", "Larceny Theft", "Fraud", "Robbery",
            ],
            "latitude": ["37.784", "37.784", "37.75", "37.75", "37.78"],
            "longitude": ["-122.414", "-122.414", "-122.42", "-122.42", "-122.41"],
            "police_district": ["Tenderloin"] * 5,
        }
    )


class TestCleanCrime:
    def test_kategori_filtre_ve_agirlik(self, cfg: Config) -> None:
        out = crime_mod.clean_crime(_raw_rows(), cfg)
        # Fraud (ağırlıksız) ve 2020 (aralık dışı) düşer → 3 satır kalır.
        assert len(out) == 3
        assert set(out["category"]) == {"Robbery", "Assault", "Larceny Theft"}
        w = dict(zip(out["category"], out["weight"], strict=True))
        assert w["Robbery"] == 1.0
        assert w["Assault"] == 0.8

    def test_gecersiz_koordinat_duser(self, cfg: Config) -> None:
        df = _raw_rows()
        df.loc[0, "latitude"] = "0"
        out = crime_mod.clean_crime(df, cfg)
        assert len(out) == 2

    def test_hafta_sonu_bayragi(self, cfg: Config) -> None:
        out = crime_mod.clean_crime(_raw_rows(), cfg)
        by_cat = out.set_index("category")
        assert bool(by_cat.loc["Assault", "is_weekend"])  # cumartesi
        assert not bool(by_cat.loc["Robbery", "is_weekend"])  # salı


class TestBands:
    def test_band_of_gece_gunduz(self) -> None:
        gece = pd.Timestamp("2022-05-10 23:30", tz="America/Los_Angeles")
        gunduz = pd.Timestamp("2022-05-10 12:00", tz="America/Los_Angeles")
        cumartesi = pd.Timestamp("2022-05-14 02:00", tz="America/Los_Angeles")
        assert crime_index.band_of(gece) == "22-24|wd"
        assert crime_index.band_of(gunduz) == "10-16|wd"
        assert crime_index.band_of(cumartesi) == "00-06|we"

    def test_tum_saatler_kapsanir(self) -> None:
        for h in range(24):
            ts = pd.Timestamp(f"2022-05-10 {h:02d}:00", tz="America/Los_Angeles")
            assert "|" in crime_index.band_of(ts)

    def test_all_bands_12(self) -> None:
        assert len(crime_index.all_bands()) == 12


class TestKernelDensity:
    def _run(self, seg_xy: np.ndarray, crime_xy: np.ndarray, w=None, bands=None):
        n = len(crime_xy)
        return crime_index.kernel_density_by_band(
            seg_ids=np.array([f"s{i}" for i in range(len(seg_xy))]),
            seg_xy=seg_xy,
            crime_xy=crime_xy,
            crime_weights=np.ones(n) if w is None else w,
            crime_bands=np.array(["10-16|wd"] * n) if bands is None else bands,
            sigma_m=150.0,
            cutoff_m=450.0,
        )

    def test_yakin_olay_uzaktan_yogun(self) -> None:
        # s0'a 50 m, s1'e 400 m mesafede tek olay → s0 yoğunluğu > s1.
        seg_xy = np.array([[0.0, 0.0], [350.0, 0.0]])
        crime_xy = np.array([[50.0, 0.0]])
        out = self._run(seg_xy, crime_xy)
        band = out[out["band"] == "10-16|wd"].set_index("segment_id")
        assert band.loc["s0", "crime_density"] > band.loc["s1", "crime_density"]

    def test_cutoff_disi_katki_yok(self) -> None:
        seg_xy = np.array([[0.0, 0.0]])
        crime_xy = np.array([[1000.0, 0.0]])  # 450 m cutoff dışı
        out = self._run(seg_xy, crime_xy)
        assert (out["crime_density"] == 0).all()
        assert (out["crime_risk"] == 0).all()

    def test_risk_sinirlari_0_100(self) -> None:
        rng = np.random.default_rng(42)
        seg_xy = rng.uniform(0, 2000, size=(30, 2))
        crime_xy = rng.uniform(0, 2000, size=(200, 2))
        out = self._run(seg_xy, crime_xy)
        assert out["crime_risk"].between(0, 100).all()

    def test_agirlik_etkisi(self) -> None:
        # Aynı mesafede ağır olay > hafif olay yoğunluğu üretir.
        seg_xy = np.array([[0.0, 0.0], [10_000.0, 0.0]])
        crime_xy = np.array([[100.0, 0.0], [10_100.0, 0.0]])
        out = self._run(seg_xy, crime_xy, w=np.array([1.0, 0.2]))
        band = out[out["band"] == "10-16|wd"].set_index("segment_id")
        assert band.loc["s0", "crime_density"] > band.loc["s1", "crime_density"]

    def test_bos_veri_graceful(self) -> None:
        seg_xy = np.array([[0.0, 0.0]])
        out = self._run(seg_xy, np.empty((0, 2)))
        assert len(out) == len(crime_index.all_bands())
        assert (out["crime_risk"] == 0).all()


class TestCrimeIndexService:
    def test_risk_lookup(self) -> None:
        idx = crime_index.CrimeIndex(
            by_band={"22-24|wd": {"a": 90}, "10-16|wd": {"a": 20}}
        )
        gece = pd.Timestamp("2022-05-11 06:30", tz="UTC")  # 23:30 yerel salı
        gunduz = pd.Timestamp("2022-05-10 19:00", tz="UTC")  # 12:00 yerel salı
        assert idx.risk("a", gece) == 90
        assert idx.risk("a", gunduz) == 20
        assert idx.risk("bilinmeyen", gece) == 0

    def test_meta_yontem_beyani(self) -> None:
        idx = crime_index.CrimeIndex(by_band={})
        meta = idx.meta()
        assert meta["method"] == "historical_density_index"
        assert len(meta["bands"]) == 12


class TestFieldMap:
    def _cfg(self, field_map: dict, weights: dict) -> Config:
        return Config(
            region_name="Test",
            bbox=BBox(north=34.08, south=34.01, east=-118.20, west=-118.29),
            date_start="2021-01-01",
            date_end="2023-06-30",
            crime=CrimeConfig(field_map=field_map, category_weights=weights),
        )

    def test_lapd_tarih_arti_hhmm(self) -> None:
        cfg = self._cfg(
            {"date": "date_occ", "time_hhmm": "time_occ",
             "category": "crm_cd_desc", "lat": "lat", "lon": "lon"},
            {"ROBBERY": 1.0},
        )
        df = pd.DataFrame(
            {
                "date_occ": ["2022-05-10T00:00:00.000", "2022-05-10T00:00:00.000"],
                "time_occ": ["0845", "2330"],
                "crm_cd_desc": ["ROBBERY", "ROBBERY"],
                "lat": ["34.05", "34.05"],
                "lon": ["-118.25", "-118.25"],
            }
        )
        out = crime_mod.clean_crime(df, cfg)
        assert len(out) == 2
        assert out["hour"].tolist() == [8, 23]
        assert out["weight"].tolist() == [1.0, 1.0]

    def test_oakland_geojson_point(self) -> None:
        cfg = self._cfg(
            {"datetime": "datetime", "category": "crimetype", "point": "location"},
            {"ROBBERY": 1.0},
        )
        cfg = cfg.model_copy(
            update={"bbox": BBox(north=37.85, south=37.77, east=-122.22, west=-122.31)}
        )
        df = pd.DataFrame(
            {
                "datetime": ["2022-05-10T14:00:00.000", "2022-05-10T15:00:00.000"],
                "crimetype": ["ROBBERY", "ROBBERY"],
                "location": [
                    {"type": "Point", "coordinates": [-122.2737, 37.8077]},
                    None,  # konumsuz kayıt düşmeli
                ],
            }
        )
        out = crime_mod.clean_crime(df, cfg)
        assert len(out) == 1
        assert out.iloc[0]["latitude"] == 37.8077
        assert out.iloc[0]["hour"] == 14

    def test_sfpd_varsayilan_field_map_geri_uyumlu(self) -> None:
        cfg = Config(
            region_name="Test",
            bbox=BBox(north=37.84, south=37.70, east=-122.34, west=-122.53),
            date_start="2021-01-01",
            date_end="2023-06-30",
            crime=CrimeConfig(category_weights={"Robbery": 1.0}),
        )
        out = crime_mod.clean_crime(_raw_rows(), cfg)
        assert len(out) == 1  # yalnız Robbery ağırlıklı
