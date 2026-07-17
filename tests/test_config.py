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
    assert cfg.date_end == date(2023, 12, 31)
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
