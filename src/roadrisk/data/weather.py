"""Hava durumu ingestion (Open-Meteo arşiv API).

`config.yaml` içindeki tarih aralığı ve sınırlayıcı kutu (bbox) için Open-Meteo
ücretsiz arşiv API'sinden saatlik hava durumu değişkenlerini indirir. Anahtar
gerektirmez. Grid adımına göre tek nokta (bbox merkezi) veya çok noktalı bir grid
üzerinden veri çeker, ham JSON yanıtlarını `raw/weather/` altında cache'ler ve
tüm noktaları uzun (long) formatta birleştirerek `interim/weather.parquet`
dosyasına yazar.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from roadrisk.config import Config, get_config

logger = logging.getLogger(__name__)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_RAW_SUBDIR = "weather"  # raw altında
WEATHER_PARQUET = "weather.parquet"  # interim altında
FORECAST_JSON = "forecast.json"  # raw/weather altında, TTL'li cache

# Open-Meteo istekleri arası HTTP zaman aşımı (saniye).
_REQUEST_TIMEOUT = 60.0
# Forecast cache tazelik süresi (saniye) — 1 saat.
_FORECAST_TTL_S = 3600


def _frange(start: float, stop: float, step: float) -> list[float]:
    """[start, stop] aralığında `step` adımlı kayan nokta listesi (stop dahil)."""
    if step <= 0:
        raise ValueError("step pozitif olmalı")
    values: list[float] = []
    # Kayan nokta birikim hatasını sınırlamak için indeks tabanlı üretim.
    n = int((stop - start) / step)
    for i in range(n + 1):
        v = start + i * step
        if v <= stop + 1e-9:
            values.append(round(v, 6))
    # Üst sınıra çok yakınsak ama tam denk gelmediysek stop'u da ekle.
    if values and abs(values[-1] - stop) > 1e-6 and values[-1] < stop:
        values.append(round(stop, 6))
    return values


def _grid_points(cfg: Config) -> list[tuple[float, float]]:
    """Çekilecek (lat, lon) noktalarını döndürür.

    `weather_grid_step_deg == 0` ise tek nokta olarak bbox merkezi kullanılır.
    `> 0` ise bbox içinde güney→kuzey ve batı→doğu yönünde bu adımla oluşturulan
    grid noktalarının kartezyen çarpımı döndürülür.
    """
    step = cfg.weather_grid_step_deg
    if step <= 0:
        return [cfg.bbox.centroid]

    lats = _frange(cfg.bbox.south, cfg.bbox.north, step)
    lons = _frange(cfg.bbox.west, cfg.bbox.east, step)
    return [(lat, lon) for lat in lats for lon in lons]


@retry(
    retry=retry_if_exception_type(requests.RequestException),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, min=2, max=60),
    reraise=True,
)
def _request_range(lat: float, lon: float, cfg: Config, start: date, end: date) -> dict:
    """Belirli [start, end] tarih aralığı için arşiv API'den ham JSON döndürür.

    tenacity ile üstel geri çekilmeli (exponential backoff) yeniden deneme
    yapılır; özellikle HTTP 429 (rate limit) durumunda istek tekrarlanır.
    `_request_point` config aralığı için bu yardımcıya delege eder; artımlı
    güncelleme (`roadrisk.data.update`) pencere-sınırlı ek aralıklar ister.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": ",".join(cfg.weather_variables),
        "timezone": "GMT",
    }
    resp = requests.get(ARCHIVE_URL, params=params, timeout=_REQUEST_TIMEOUT)
    # 429 ve 5xx için yeniden denenebilir hata fırlat.
    if resp.status_code == 429 or resp.status_code >= 500:
        raise requests.HTTPError(
            f"Yeniden denenebilir HTTP {resp.status_code}: {resp.url}", response=resp
        )
    resp.raise_for_status()
    return resp.json()


def _request_point(lat: float, lon: float, cfg: Config) -> dict:
    """Tek grid noktası için config tarih aralığının arşiv JSON yanıtını döndürür.

    Yeniden deneme dahil tüm işi `_request_range`'e delege eder.
    """
    return _request_range(lat, lon, cfg, cfg.date_start, cfg.date_end)


def _point_json_path(raw_dir: Path, lat: float, lon: float) -> Path:
    """Bir grid noktasının ham JSON cache yolunu döndürür."""
    return raw_dir / f"point_{lat}_{lon}.json"


def _fetch_point_json(
    lat: float, lon: float, cfg: Config, raw_dir: Path, *, use_cache: bool
) -> dict:
    """Bir noktanın ham JSON'unu cache'ten okur veya API'den indirip cache'ler."""
    cache_path = _point_json_path(raw_dir, lat, lon)
    if use_cache and cache_path.exists():
        logger.info("Cache'ten okunuyor: %s", cache_path.name)
        with cache_path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    logger.info("Arşiv API'den indiriliyor: lat=%s lon=%s", lat, lon)
    payload = _request_point(lat, lon, cfg)
    with cache_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    return payload


def _point_frame(payload: dict, lat: float, lon: float, cfg: Config) -> pd.DataFrame:
    """Tek noktanın ham JSON'unu uzun formatta DataFrame'e dönüştürür."""
    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    data: dict[str, object] = {
        "time_utc": pd.to_datetime(times, utc=True),
        "lat": lat,
        "lon": lon,
    }
    for var in cfg.weather_variables:
        # Değişken yanıtta yoksa NaN ile doldur (kolon şeması sabit kalsın).
        data[var] = hourly.get(var, [None] * len(times))
    return pd.DataFrame(data)


def fetch_weather(cfg: Config, *, use_cache: bool = True) -> pd.DataFrame:
    """Grid noktaları için saatlik hava durumu verisini çeker ve birleştirir.

    Her grid noktası için Open-Meteo arşiv API'sinden saatlik veri indirilir; ham
    JSON `raw/weather/point_{lat}_{lon}.json` olarak cache'lenir (varsa tekrar
    indirilmez). Tüm noktalar uzun formatta birleştirilerek
    `interim/weather.parquet` dosyasına yazılır.

    `use_cache=True` ve parquet dosyası mevcutsa hesaplama yapılmadan doğrudan o
    dosya okunup döndürülür.

    Dönen DataFrame kolonları:
      - ``time_utc`` (datetime64[ns, UTC])
      - ``lat`` (float)
      - ``lon`` (float)
      - ``cfg.weather_variables`` listesindeki her değişken için birer sütun
    """
    interim_dir = cfg.paths.resolved("interim")
    parquet_path = interim_dir / WEATHER_PARQUET

    if use_cache and parquet_path.exists():
        logger.info("Mevcut parquet okunuyor: %s", parquet_path)
        return pd.read_parquet(parquet_path)

    raw_dir = cfg.paths.resolved("raw") / WEATHER_RAW_SUBDIR
    raw_dir.mkdir(parents=True, exist_ok=True)

    points = _grid_points(cfg)
    logger.info("%d grid noktası için hava durumu çekilecek", len(points))

    frames: list[pd.DataFrame] = []
    for lat, lon in points:
        payload = _fetch_point_json(lat, lon, cfg, raw_dir, use_cache=use_cache)
        frames.append(_point_frame(payload, lat, lon, cfg))

    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["lat", "lon", "time_utc"]).reset_index(drop=True)

    df.to_parquet(parquet_path, index=False)
    logger.info("Parquet yazıldı: %s (%d satır)", parquet_path, len(df))
    return df


@retry(
    retry=retry_if_exception_type(requests.RequestException),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, min=2, max=60),
    reraise=True,
)
def _request_forecast(lat: float, lon: float, cfg: Config) -> dict:
    """Önümüzdeki 48 saat için Open-Meteo forecast API'den saatlik veri çeker.

    Arşivle AYNI değişken listesi istenir; downstream kod kaynaktan bağımsız
    kalır (şema eşitliği testle doğrulanır).
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(cfg.weather_variables),
        "forecast_days": 3,  # 48 saatlik pencereyi güvenle kapsar
        "timezone": "GMT",
    }
    resp = requests.get(FORECAST_URL, params=params, timeout=_REQUEST_TIMEOUT)
    if resp.status_code == 429 or resp.status_code >= 500:
        raise requests.HTTPError(
            f"Yeniden denenebilir HTTP {resp.status_code}: {resp.url}", response=resp
        )
    resp.raise_for_status()
    return resp.json()


def fetch_forecast(cfg: Config, *, use_cache: bool = True) -> pd.DataFrame:
    """48s hava TAHMİNİNİ döndürür (arşivle aynı kolon şeması).

    Cache: `raw/weather/forecast.json`, 1 saat TTL — tahmin verisi sık değişir,
    süresi dolunca yeniden çekilir. Dönen çerçeve `fetch_weather` ile kolon-eş
    olduğundan `_add_weather` her iki kaynağı da aynı şekilde işler.
    DÜRÜSTLÜK: bu satırlar TAHMİNDİR; API yanıtlarında `mode="forecast"`
    etiketiyle sunulur (geçmiş replay'den ayrık).
    """
    import time

    raw_dir = cfg.paths.resolved("raw") / WEATHER_RAW_SUBDIR
    raw_dir.mkdir(parents=True, exist_ok=True)
    cache_path = raw_dir / FORECAST_JSON
    lat, lon = cfg.bbox.centroid

    payload: dict | None = None
    if use_cache and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        if time.time() - cached.get("fetched_at", 0) < _FORECAST_TTL_S:
            payload = cached["payload"]
    if payload is None:
        logger.info("Forecast API'den indiriliyor: lat=%s lon=%s", lat, lon)
        payload = _request_forecast(lat, lon, cfg)
        cache_path.write_text(
            json.dumps({"fetched_at": time.time(), "payload": payload}),
            encoding="utf-8",
        )
    return _point_frame(payload, lat, lon, cfg)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    _cfg = get_config()
    _df = fetch_weather(_cfg)

    n_points = _df[["lat", "lon"]].drop_duplicates().shape[0]
    logger.info("Nokta sayısı: %d", n_points)
    logger.info("Satır sayısı: %d", len(_df))
    if not _df.empty:
        logger.info(
            "Zaman aralığı: %s → %s",
            _df["time_utc"].min(),
            _df["time_utc"].max(),
        )
        logger.info("Değişken başına null oranı:")
        for _var in _cfg.weather_variables:
            if _var in _df.columns:
                _ratio = _df[_var].isna().mean()
                logger.info("  %s: %.4f", _var, _ratio)
