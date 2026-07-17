"""Faz 1: hava modülü saf (ağsız) fonksiyon testleri."""

from __future__ import annotations

from roadrisk.config import load_config
from roadrisk.data import weather


def test_grid_points_single_when_step_zero() -> None:
    cfg = load_config()
    cfg = cfg.model_copy(update={"weather_grid_step_deg": 0.0})
    pts = weather._grid_points(cfg)
    assert len(pts) == 1
    lat, lon = pts[0]
    assert cfg.bbox.south <= lat <= cfg.bbox.north
    assert cfg.bbox.west <= lon <= cfg.bbox.east


def test_grid_points_multiple_when_step_positive() -> None:
    cfg = load_config()
    cfg = cfg.model_copy(update={"weather_grid_step_deg": 0.05})
    pts = weather._grid_points(cfg)
    assert len(pts) > 1
    for lat, lon in pts:
        assert cfg.bbox.south <= lat <= cfg.bbox.north
        assert cfg.bbox.west <= lon <= cfg.bbox.east
