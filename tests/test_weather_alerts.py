"""v4 / O1a: hava uyarısı eşik kuralı testleri (ağsız, saf fonksiyon)."""

from __future__ import annotations

from roadrisk.api.main import _eval_weather_alerts
from roadrisk.config import WeatherAlertsConfig


def test_esik_alti_uyari_yok() -> None:
    wa = WeatherAlertsConfig()
    wx = {"precipitation": 0.5, "wind_speed_10m": 10.0, "weather_code": 3.0}
    assert _eval_weather_alerts(wx, wa) == []


def test_yagis_esigi_uyari() -> None:
    wa = WeatherAlertsConfig(precip_mm=2.5)
    alerts = _eval_weather_alerts({"precipitation": 4.0}, wa)
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "precip"


def test_ruzgar_ve_firtina() -> None:
    wa = WeatherAlertsConfig(wind_kmh=40.0, storm_weather_code=95)
    alerts = _eval_weather_alerts(
        {"wind_speed_10m": 55.0, "weather_code": 96.0}, wa
    )
    kinds = {a["kind"] for a in alerts}
    assert kinds == {"wind", "storm"}


def test_eksik_deger_uyari_uretmez() -> None:
    """None değer (veri yok) uyarı üretmez — uydurma yok."""
    wa = WeatherAlertsConfig()
    assert _eval_weather_alerts({"precipitation": None}, wa) == []
    assert _eval_weather_alerts({}, wa) == []
