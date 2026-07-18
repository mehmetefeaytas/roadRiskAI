"""D1: Canlı veri güncelleme testleri — ağsız, mock'lu.

Gerçek ağa ÇIKILMAZ: Socrata (`requests.get`), Open-Meteo (`_request_range`) ve
data.ca.gov (`download_crashes`) çağrıları monkeypatch ile taklit edilir.
"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import geopandas as gpd
import pandas as pd
import pytest

from roadrisk.config import BBox, Config, CrimeConfig, Paths
from roadrisk.data import crime as crime_mod
from roadrisk.data import update as update_mod
from roadrisk.data import weather as weather_mod


@pytest.fixture()
def cfg(tmp_path) -> Config:
    return Config(
        region_name="Test",
        bbox=BBox(north=37.84, south=37.70, east=-122.34, west=-122.53),
        date_start="2021-01-01",
        date_end="2023-06-30",
        crime=CrimeConfig(category_weights={"Robbery": 1.0}),
        weather_variables=["precipitation"],
        paths=Paths(
            raw=str(tmp_path / "raw"),
            interim=str(tmp_path / "interim"),
            processed=str(tmp_path / "processed"),
        ),
    )


class _FakeResponse:
    """requests.get yerine geçen minimal Socrata yanıtı."""

    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def raise_for_status(self) -> None:
        return None

    def json(self) -> list[dict]:
        return self._rows


def _seed_crime(cfg: Config, last_local: str) -> None:
    """Tek satırlık suç parquet'i oluşturur (son kayıt yerel `last_local`)."""
    dt_local = pd.Series(pd.to_datetime([last_local])).dt.tz_localize("America/Los_Angeles")
    gdf = gpd.GeoDataFrame(
        {
            "incident_dt_local": dt_local,
            "incident_dt_utc": dt_local.dt.tz_convert("UTC"),
            "hour": [12],
            "is_weekend": [False],
            "category": ["Robbery"],
            "police_district": ["Test"],
            "latitude": [37.78],
            "longitude": [-122.41],
            "weight": [1.0],
        },
        geometry=gpd.points_from_xy([-122.41], [37.78]),
        crs="EPSG:4326",
    )
    gdf.to_parquet(cfg.paths.resolved("interim") / crime_mod.CRIME_PARQUET)


def _seed_weather(cfg: Config, last_utc: str) -> None:
    """Son saati `last_utc` olan 3 saatlik hava parquet'i oluşturur."""
    times = pd.date_range(end=pd.Timestamp(last_utc, tz="UTC"), periods=3, freq="h")
    df = pd.DataFrame({"time_utc": times, "lat": 37.768, "lon": -122.4375, "precipitation": 0.0})
    df.to_parquet(cfg.paths.resolved("interim") / weather_mod.WEATHER_PARQUET, index=False)


class TestUpdateCrime:
    def test_son_tarih_filtresi_dogru_where_uretir(self, cfg: Config, monkeypatch) -> None:
        """(a) $where: son yerel zamandan `>` ve pencere sonundan `<=` sınırlı."""
        _seed_crime(cfg, "2023-06-15 23:30")
        captured: list[dict] = []

        def fake_get(url, params=None, headers=None, timeout=None):
            captured.append(params)
            return _FakeResponse([])

        monkeypatch.setattr(crime_mod.requests, "get", fake_get)
        out = update_mod.update_crime(cfg)

        assert len(captured) == 1
        assert captured[0]["$where"] == (
            "incident_datetime > '2023-06-15T23:30:00'"
            " and incident_datetime <= '2023-06-30T23:59:59'"
        )
        assert captured[0]["$order"] == "incident_datetime"
        assert out == {
            "yeni_kayit": 0,
            "son_tarih": str(
                pd.Timestamp("2023-06-15 23:30", tz="America/Los_Angeles").tz_convert("UTC")
            ),
            "durum": "guncel",
        }

    def test_append_idempotent(self, cfg: Config, monkeypatch) -> None:
        """(b) Aynı yeni kayıtlar iki kez dönse de ikinci çağrı 0 yeni ekler."""
        _seed_crime(cfg, "2023-06-15 23:30")
        rows = [
            {
                "incident_datetime": "2023-06-30T12:00:00",
                "incident_category": "Robbery",
                "latitude": "37.784",
                "longitude": "-122.414",
            }
        ]
        calls = {"fetch": 0, "index": 0}

        def fake_get(url, params=None, headers=None, timeout=None):
            calls["fetch"] += 1
            return _FakeResponse(rows)

        monkeypatch.setattr(crime_mod.requests, "get", fake_get)
        monkeypatch.setattr(
            update_mod,
            "build_crime_index",
            lambda c: calls.__setitem__("index", calls["index"] + 1),
        )

        first = update_mod.update_crime(cfg)
        assert first["yeni_kayit"] == 1
        assert first["durum"] == "eklendi"
        assert calls["index"] == 1  # yeni kayıt geldi → indeks yeniden kuruldu

        second = update_mod.update_crime(cfg)
        assert second["yeni_kayit"] == 0
        assert second["durum"] == "guncel"
        assert calls["fetch"] == 1  # son tarih ilerledi → ikinci çağrı ağa çıkmadı
        assert calls["index"] == 1  # 0 yeni → indeks yeniden kurulmadı

        merged = gpd.read_parquet(cfg.paths.resolved("interim") / crime_mod.CRIME_PARQUET)
        assert len(merged) == 2  # mükerrer yok

    def test_pencere_sonundaki_kayit_guncel_doner(self, cfg: Config, monkeypatch) -> None:
        """Son kayıt pencere son gününde ise hiç istek atılmaz."""
        _seed_crime(cfg, "2023-06-30 08:00")

        def boom(*args, **kwargs):
            raise AssertionError("ağa çıkılmamalıydı")

        monkeypatch.setattr(crime_mod.requests, "get", boom)
        out = update_mod.update_crime(cfg)
        assert out["yeni_kayit"] == 0
        assert out["durum"] == "guncel"

    def test_arcgis_kaynagi_atlanir(self, cfg: Config, monkeypatch) -> None:
        """cfg.crime'da arcgis_urls varsa güncelleme 'desteklenmiyor' ile atlanır."""
        arcgis_crime = SimpleNamespace(arcgis_urls=["https://ornek/arcgis"])
        cfg2 = cfg.model_copy(update={"crime": arcgis_crime})

        def boom(*args, **kwargs):
            raise AssertionError("ağa çıkılmamalıydı")

        monkeypatch.setattr(crime_mod.requests, "get", boom)
        out = update_mod.update_crime(cfg2)
        assert out == {"yeni_kayit": 0, "son_tarih": None, "durum": "desteklenmiyor"}


class TestUpdateWeather:
    def test_dogru_start_end_istenir(self, cfg: Config, monkeypatch) -> None:
        """(c) start = son saatin ertesi günü, end = cfg.date_end (pencere sınırı)."""
        _seed_weather(cfg, "2023-06-10 23:00")
        captured: list[tuple[date, date]] = []

        def fake_range(lat, lon, c, start, end):
            captured.append((start, end))
            times = pd.date_range("2023-06-11", "2023-06-30 23:00", freq="h", tz="UTC")
            return {
                "hourly": {
                    "time": [t.strftime("%Y-%m-%dT%H:%M") for t in times],
                    "precipitation": [0.0] * len(times),
                }
            }

        monkeypatch.setattr(weather_mod, "_request_range", fake_range)
        out = update_mod.update_weather(cfg)

        assert captured == [(date(2023, 6, 11), date(2023, 6, 30))]
        assert out["durum"] == "eklendi"
        assert out["yeni_satir"] == 20 * 24  # 11-30 haziran = 20 tam gün

        merged = pd.read_parquet(cfg.paths.resolved("interim") / weather_mod.WEATHER_PARQUET)
        assert merged["time_utc"].max() == pd.Timestamp("2023-06-30 23:00", tz="UTC")
        assert merged["time_utc"].is_unique  # mükerrer saat yok

    def test_pencere_sonunda_guncel_doner(self, cfg: Config, monkeypatch) -> None:
        """Son saat pencere sonundaysa hiç istek atılmaz (SF no-op senaryosu)."""
        _seed_weather(cfg, "2023-06-30 23:00")

        def boom(*args, **kwargs):
            raise AssertionError("ağa çıkılmamalıydı")

        monkeypatch.setattr(weather_mod, "_request_range", boom)
        out = update_mod.update_weather(cfg)
        assert out["yeni_satir"] == 0
        assert out["durum"] == "guncel"


class TestUpdateCrashes:
    def _touch_years(self, cfg: Config, years) -> None:
        raw_dir = cfg.paths.resolved("raw") / "crashes"
        raw_dir.mkdir(parents=True, exist_ok=True)
        for year in years:
            (raw_dir / f"crashes_{year}.csv").write_text("mevcut")

    def test_eksik_yil_tespiti(self, cfg: Config, monkeypatch) -> None:
        """(d) Pencere içi eksik indirilir; pencere dışı eksikler yalnız raporlanır."""
        self._touch_years(cfg, [2021, 2023])  # 2022 pencere içi eksik
        downloaded: list[int] = []

        def fake_download(c):
            raw_dir = c.paths.resolved("raw") / "crashes"
            for year in range(c.date_start.year, c.date_end.year + 1):
                dest = raw_dir / f"crashes_{year}.csv"
                if not dest.exists():
                    downloaded.append(year)
                    dest.write_text("indirildi")
            return []

        monkeypatch.setattr("roadrisk.data.crashes.download_crashes", fake_download)
        out = update_mod.update_crashes(cfg)

        assert downloaded == [2022]
        assert out["indirilen"] == [2022]
        assert out["durum"] == "indirildi"
        # 2019/2020/2024/2025 kaynak listesinde var ama pencere dışı → indirilmez.
        assert out["pencere_disi_eksik"] == [2019, 2020, 2024, 2025]

    def test_hepsi_mevcutsa_guncel(self, cfg: Config, monkeypatch) -> None:
        self._touch_years(cfg, range(2019, 2026))
        monkeypatch.setattr("roadrisk.data.crashes.download_crashes", lambda c: [])
        out = update_mod.update_crashes(cfg)
        assert out == {"indirilen": [], "pencere_disi_eksik": [], "durum": "guncel"}
