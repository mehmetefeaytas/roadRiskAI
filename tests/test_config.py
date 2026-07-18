"""Faz 0: konfigürasyon yükleyici testleri (ağsız)."""

from __future__ import annotations

from datetime import date

import pytest

from roadrisk import load_config
from roadrisk.config import BBox, Config


def test_load_config_defaults() -> None:
    cfg = load_config()
    assert isinstance(cfg, Config)
    assert cfg.region_name
    assert cfg.segment_length_m == 100
    assert cfg.date_start == date(2021, 1, 1)
    assert cfg.date_end == date(2023, 6, 30)
    assert cfg.target == "crash_occurred"
    assert cfg.neg_pos_ratio > 0


def test_bbox_centroid_within_bounds() -> None:
    cfg = load_config()
    lat, lon = cfg.bbox.centroid
    assert cfg.bbox.south <= lat <= cfg.bbox.north
    assert cfg.bbox.west <= lon <= cfg.bbox.east


def test_bbox_rejects_invalid_latitude() -> None:
    with pytest.raises(ValueError):
        BBox(north=200.0, south=0.0, east=0.0, west=0.0)


def test_date_end_after_start() -> None:
    with pytest.raises(ValueError):
        Config.model_validate(
            {
                "region_name": "x",
                "bbox": {"north": 1, "south": 0, "east": 1, "west": 0},
                "date_start": "2023-01-01",
                "date_end": "2022-01-01",
            }
        )


def test_paths_resolved_creates_dir() -> None:
    cfg = load_config()
    raw = cfg.paths.resolved("raw")
    assert raw.exists() and raw.is_dir()


class TestRegionMerge:
    def test_region_derin_birlestirme(self, tmp_path, monkeypatch) -> None:
        from roadrisk import config as config_mod

        cfg = config_mod.load_config(region="los_angeles")
        assert "Los Angeles" in cfg.region_name
        assert cfg.place is None
        assert cfg.bbox.north == 34.105  # v3.1 genişletilmiş merkez kuşak
        # Bölge dosyasında olmayan anahtarlar tabandan gelir.
        assert cfg.date_start.year == 2021
        assert cfg.personas  # taban personas korunur
        # LA suç katmanı LAPD sağlayıcısıyla açık (field_map: date+HHMM).
        assert cfg.crime is not None
        assert "lacity.org" in cfg.crime.socrata_url
        assert cfg.crime.field_map["date"] == "date_occ"
        # Yollar SF'den ayrık.
        assert cfg.paths.raw == "data/la/raw"

    def test_env_ile_bolge(self, monkeypatch) -> None:
        from roadrisk import config as config_mod

        monkeypatch.setenv("ROADRISK_REGION", "san_francisco")
        cfg = config_mod.load_config()
        assert "San Francisco" in cfg.region_name

    def test_bilinmeyen_bolge_hatasi(self) -> None:
        import pytest as _pytest

        from roadrisk import config as config_mod

        with _pytest.raises(FileNotFoundError, match="Mevcutlar"):
            config_mod.load_config(region="olmayan_sehir")
