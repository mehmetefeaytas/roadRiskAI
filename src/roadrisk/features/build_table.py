"""Faz 2: modelleme tablosu üretimi (feature engineering).

Satırlar `(segment_id, saat)` ile anahtarlanır. Pozitifler: en az bir kazanın
eşleştiği segment-saatler. Negatifler: kazasız segment-saatlerden örneklenir.

Negatif örnekleme tasarımı (dokümante):
    Segment-saat uzayı çok büyük ve aşırı dengesizdir. Negatifleri, POZİTİF
    dağılıma göre eşleştirerek örnekliyoruz: her negatif için rastgele bir
    pozitif satır seçilir, onun `segment_id` ve `günün-saati` alınır, aralıktan
    rastgele bir tarih atanır. Böylece negatifler pozitiflerle AYNI segment ve
    aynı saat-dağılımına sahip olur; model "hangi segment" ezberi yerine
    hava/zaman/tarihsel sinyali öğrenmeye zorlanır. Oran `neg_pos_ratio`.

Sızıntı (leakage) güvenliği:
    Tarihsel kaza sayıları bir satırın zaman damgasından KESİNLİKLE ÖNCEKİ
    kazalarla hesaplanır (`crash_dt_utc < t`); gelecekteki veya aynı saatteki
    kaza asla dahil edilmez.

`visibility` DÜŞÜRÜLÜR: Open-Meteo arşivi (ERA5) bu değişkeni döndürmez
(%100 null); sahte değer üretilmez.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import holidays
import numpy as np
import pandas as pd
from astral import LocationInfo
from astral.sun import sun

from roadrisk.config import Config, get_config
from roadrisk.data import weather as weather_mod
from roadrisk.features import map_match

if TYPE_CHECKING:
    import geopandas as gpd

logger = logging.getLogger(__name__)

MODEL_TABLE_PARQUET = "model_table.parquet"
_LOCAL_TZ = "America/Los_Angeles"
# ERA5 arşivinde bulunmadığı için modelden çıkarılan değişkenler.
_DROP_WEATHER = {"visibility"}


# --------------------------------------------------------------------------- #
# Pozitif / negatif örnekleme
# --------------------------------------------------------------------------- #


def _positives(matched: pd.DataFrame) -> pd.DataFrame:
    """Eşleşen kazaları (segment_id, saat) pozitiflerine indirger."""
    df = matched.copy()
    df["timestamp_utc"] = df["crash_dt_utc"].dt.floor("h")
    grp = (
        df.groupby(["segment_id", "timestamp_utc"], as_index=False)
        .size()
        .rename(columns={"size": "crash_count"})
    )
    grp["crash_occurred"] = 1
    return grp


def _sample_negatives(
    positives: pd.DataFrame,
    cfg: Config,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Pozitif segment + günün-saati dağılımına göre negatif örnekler.

    Aynı (segment_id, timestamp) bir pozitifle veya başka bir negatifle
    çakışırsa yeniden örneklenir.
    """
    n_neg = int(round(cfg.neg_pos_ratio * len(positives)))
    pos_keys = set(zip(positives["segment_id"], positives["timestamp_utc"], strict=True))

    # Pozitiflerin segment + saat-of-day + yerel tarih aralığı.
    pos_segments = positives["segment_id"].to_numpy()
    pos_hours = positives["timestamp_utc"].dt.tz_convert("UTC").dt.hour.to_numpy()

    start = pd.Timestamp(cfg.date_start, tz="UTC")
    end = pd.Timestamp(cfg.date_end, tz="UTC") + pd.Timedelta(days=1)
    total_days = (end - start).days

    neg_keys: set[tuple[str, pd.Timestamp]] = set()
    attempts = 0
    max_attempts = n_neg * 50
    while len(neg_keys) < n_neg and attempts < max_attempts:
        attempts += 1
        i = rng.integers(0, len(positives))
        seg = pos_segments[i]
        hour = int(pos_hours[i])
        day_offset = int(rng.integers(0, total_days))
        ts = start + pd.Timedelta(days=day_offset, hours=hour)
        key = (seg, ts)
        if key in pos_keys or key in neg_keys:
            continue
        neg_keys.add(key)

    if len(neg_keys) < n_neg:
        logger.warning(
            "Hedeflenen %d negatiften yalnızca %d örneklendi (uzay dolu).",
            n_neg, len(neg_keys),
        )

    seg_ids, timestamps = zip(*neg_keys, strict=True)
    neg = pd.DataFrame(
        {
            "segment_id": list(seg_ids),
            "timestamp_utc": pd.DatetimeIndex(timestamps),
            "crash_count": 0,
            "crash_occurred": 0,
        }
    )
    return neg


# --------------------------------------------------------------------------- #
# Öznitelik ekleme
# --------------------------------------------------------------------------- #


def _add_temporal(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Yerel saate göre zamansal öznitelikler ekler (hour, dow, dark, holiday)."""
    local = df["timestamp_utc"].dt.tz_convert(_LOCAL_TZ)
    df["hour"] = local.dt.hour
    df["day_of_week"] = local.dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)

    lat, lon = cfg.bbox.centroid
    loc = LocationInfo(latitude=lat, longitude=lon)
    tz = ZoneInfo(_LOCAL_TZ)
    # Güneş doğuş/batış saatlerini benzersiz tarih başına bir kez hesapla.
    dates = local.dt.date
    sun_map: dict[object, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for d in dates.unique():
        s = sun(loc.observer, date=d, tzinfo=tz)
        sun_map[d] = (pd.Timestamp(s["sunrise"]), pd.Timestamp(s["sunset"]))

    local_idx = pd.DatetimeIndex(local)
    sunrise = pd.DatetimeIndex([sun_map[d][0] for d in dates])
    sunset = pd.DatetimeIndex([sun_map[d][1] for d in dates])
    df["is_dark"] = ((local_idx < sunrise) | (local_idx > sunset)).astype(int)

    years = range(cfg.date_start.year, cfg.date_end.year + 1)
    us_holidays = holidays.US(years=list(years))
    df["is_holiday"] = dates.map(lambda d: d in us_holidays).astype(int)
    return df


def _add_weather(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Saatlik hava durumunu zaman damgasına göre ekler (visibility düşürülür)."""
    wx = weather_mod.fetch_weather(cfg)
    wx = wx.drop(columns=[c for c in _DROP_WEATHER if c in wx.columns])
    # Tek nokta: zaman bazlı ortalama (grid ise noktalar arası ortalama).
    wx_vars = [c for c in wx.columns if c not in {"time_utc", "lat", "lon"}]
    wx_hourly = wx.groupby("time_utc", as_index=False)[wx_vars].mean()
    wx_hourly = wx_hourly.rename(columns={"time_utc": "timestamp_utc"})
    return df.merge(wx_hourly, on="timestamp_utc", how="left")


def _add_road(df: pd.DataFrame, segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Segment geometri/öznitelik alanlarını segment_id üzerinden ekler."""
    seg = segments.copy()
    # Centroid metrik CRS'de hesaplanır (geographic CRS uyarısını önler), sonra 4326.
    centroids = seg.geometry.to_crs(3857).centroid.to_crs(4326)
    road_cols = [
        "segment_id", "highway", "length_m", "lanes", "maxspeed_kph",
        "sinuosity", "junction_degree", "oneway",
    ]
    seg_feat = seg[road_cols].copy()
    seg_feat["seg_lat"] = centroids.y.to_numpy()
    seg_feat["seg_lon"] = centroids.x.to_numpy()
    return df.merge(seg_feat, on="segment_id", how="left")


def _add_historical(df: pd.DataFrame, matched: pd.DataFrame) -> pd.DataFrame:
    """Sızıntı-güvenli tarihsel kaza sayıları (t'den KESİNLİKLE önce)."""
    # Segment başına sıralı kaza zaman damgaları.
    crash_times: dict[str, np.ndarray] = {}
    for seg, grp in matched.groupby("segment_id"):
        crash_times[seg] = np.sort(grp["crash_dt_utc"].to_numpy())

    hist_all = np.zeros(len(df), dtype=np.int64)
    hist_30d = np.zeros(len(df), dtype=np.int64)
    ts_values = df["timestamp_utc"].to_numpy()
    seg_values = df["segment_id"].to_numpy()
    window = np.timedelta64(30, "D")

    for idx in range(len(df)):
        times = crash_times.get(seg_values[idx])
        if times is None:
            continue
        t = ts_values[idx]
        # t'den KESİNLİKLE önce (searchsorted 'left' → < t).
        before = np.searchsorted(times, t, side="left")
        hist_all[idx] = before
        lower = np.searchsorted(times, t - window, side="left")
        hist_30d[idx] = before - lower

    df["hist_crash_count"] = hist_all
    df["hist_crash_30d"] = hist_30d
    return df


# --------------------------------------------------------------------------- #
# Ana akış
# --------------------------------------------------------------------------- #


def build_model_table(cfg: Config | None = None) -> pd.DataFrame:
    """Uçtan uca modelleme tablosunu üretir ve processed'e kaydeder."""
    cfg = cfg or get_config()
    rng = np.random.default_rng(cfg.random_seed)

    segments = map_match.build_segments(cfg)
    matched = map_match.match_crashes(cfg)

    positives = _positives(matched)
    negatives = _sample_negatives(positives, cfg, rng)
    logger.info(
        "Pozitif: %d, Negatif: %d (oran ~%.1f)",
        len(positives), len(negatives), len(negatives) / max(len(positives), 1),
    )

    table = pd.concat([positives, negatives], ignore_index=True)
    table = _add_temporal(table, cfg)
    table = _add_weather(table, cfg)
    table = _add_road(table, segments)
    table = _add_historical(table, matched)

    # Karıştır (deterministik).
    table = table.sample(frac=1.0, random_state=cfg.random_seed).reset_index(drop=True)

    path = cfg.paths.resolved("processed") / MODEL_TABLE_PARQUET
    table.to_parquet(path)

    pos_rate = table["crash_occurred"].mean()
    logger.info("Modelleme tablosu yazıldı: %s (%d satır)", path, len(table))
    logger.info("Pozitif oranı (class balance): %.3f", pos_rate)
    logger.info("Kolonlar: %s", list(table.columns))
    return table


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    tbl = build_model_table()
    with pd.option_context("display.max_columns", None, "display.width", 160):
        logger.info("Örnek satırlar:\n%s", tbl.head(3).to_string())
        logger.info("Null oranları:\n%s", tbl.isna().mean().round(3).to_string())
