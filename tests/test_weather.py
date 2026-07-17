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


def test_forecast_frame_arsivle_kolon_es(monkeypatch, tmp_path) -> None:
    """fetch_forecast çıktısı arşiv şemasıyla kolon-eş olmalı (kaynak-bağımsızlık)."""
    cfg = load_config()
    cfg = cfg.model_copy(
        update={"paths": cfg.paths.model_copy(update={"raw": str(tmp_path)})}
    )
    times = ["2026-07-17T00:00", "2026-07-17T01:00"]
    payload = {
        "hourly": {"time": times}
        | {v: [0.0, 1.0] for v in cfg.weather_variables}
    }
    monkeypatch.setattr(weather, "_request_forecast", lambda lat, lon, c: payload)
    fc = weather.fetch_forecast(cfg, use_cache=False)
    expected = ["time_utc", "lat", "lon", *cfg.weather_variables]
    assert list(fc.columns) == expected
    assert fc["time_utc"].dt.tz is not None
    assert len(fc) == 2


def test_forecast_ttl_cache(monkeypatch, tmp_path) -> None:
    """TTL içinde ikinci çağrı API'ye gitmemeli."""
    cfg = load_config()
    cfg = cfg.model_copy(
        update={"paths": cfg.paths.model_copy(update={"raw": str(tmp_path)})}
    )
    payload = {
        "hourly": {"time": ["2026-07-17T00:00"]}
        | {v: [0.5] for v in cfg.weather_variables}
    }
    calls = {"n": 0}

    def fake(lat, lon, c):
        calls["n"] += 1
        return payload

    monkeypatch.setattr(weather, "_request_forecast", fake)
    weather.fetch_forecast(cfg)
    weather.fetch_forecast(cfg)
    assert calls["n"] == 1
