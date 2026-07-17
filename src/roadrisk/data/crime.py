"""SFPD suç olayı (incident) verisi ingestion modülü — GERÇEK VERİ.

DataSF "Police Department Incident Reports: 2018 to Present" veri setini
Socrata API'sinden (loginsiz) sayfalı olarak indirir, `config.yaml`'daki tarih
aralığı + bbox'a göre filtreler ve kategori ağırlığı atar. Sonuç
`interim/crime.parquet` olarak önbelleğe alınır.

DÜRÜSTLÜK: Bu modül yalnızca gerçek SFPD kayıtlarını taşır; hiçbir olay
üretilmez. Kategori ağırlıkları config'te açıkça listelenir; listede olmayan
kategoriler suç indeksine GİRMEZ.

Kullanım:
    uv run python -m roadrisk.data.crime
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point
from tenacity import retry, stop_after_attempt, wait_exponential

from roadrisk.config import Config, get_config

logger = logging.getLogger(__name__)

#: raw altında ham JSON sayfalarının tutulduğu alt dizin.
CRIME_RAW_SUBDIR = "crime"

#: interim altında önbellek parquet dosyası adı.
CRIME_PARQUET = "crime.parquet"

#: Socrata sayfa boyutu (API üst sınırı 50k civarı güvenli).
PAGE_SIZE = 50_000

_SELECT_FIELDS = (
    "incident_datetime,incident_category,latitude,longitude,police_district"
)
_LOCAL_TZ = "America/Los_Angeles"
_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0"}


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True,
)
def _fetch_page(url: str, params: dict) -> list[dict]:
    """Tek Socrata sayfasını indirir (3 deneme, exponential backoff)."""
    resp = requests.get(url, params=params, headers=_HTTP_HEADERS, timeout=(30, 300))
    resp.raise_for_status()
    return resp.json()


def download_crime(cfg: Config) -> list[Path]:
    """Tarih aralığındaki SFPD olaylarını sayfalı indirir ve JSON'a yazar.

    Sayfa dosyası zaten mevcutsa yeniden indirilmez (önbellek). Son sayfa
    `PAGE_SIZE`'dan kısa gelince durur.

    Returns:
        İndirilen/mevcut JSON sayfa dosyalarının listesi (sayfa sırasına göre).
    """
    if cfg.crime is None:
        logger.warning("config.crime tanımlı değil; suç verisi indirilmiyor.")
        return []

    raw_dir = cfg.paths.resolved("raw") / CRIME_RAW_SUBDIR
    raw_dir.mkdir(parents=True, exist_ok=True)

    where = (
        f"incident_datetime between '{cfg.date_start}T00:00:00'"
        f" and '{cfg.date_end}T23:59:59'"
    )
    paths: list[Path] = []
    page = 0
    while True:
        dest = raw_dir / f"page_{page:03d}.json"
        if dest.exists():
            rows = json.loads(dest.read_text())
            logger.info("Önbellek mevcut: %s (%d satır)", dest.name, len(rows))
        else:
            params = {
                "$select": _SELECT_FIELDS,
                "$where": where,
                "$order": "incident_datetime",
                "$limit": PAGE_SIZE,
                "$offset": page * PAGE_SIZE,
            }
            rows = _fetch_page(cfg.crime.socrata_url, params)
            dest.write_text(json.dumps(rows))
            logger.info("İndirildi: %s (%d satır)", dest.name, len(rows))
        paths.append(dest)
        if len(rows) < PAGE_SIZE:
            break
        page += 1
    return paths


def load_crime(cfg: Config, *, use_cache: bool = True) -> gpd.GeoDataFrame:
    """Suç olaylarını yükler, temizler, ağırlık atar; GeoDataFrame döndürür.

    Temizlik: geçersiz koordinat/zaman düşülür, bbox + tarih aralığı filtresi
    uygulanır. `weight` kolonu config `crime.category_weights`'ten gelir;
    ağırlığı 0/tanımsız kategoriler DÜŞÜLÜR (indekse girmezler).

    Returns:
        WGS84 noktalı GeoDataFrame: incident_dt_utc, incident_dt_local, hour,
        is_weekend, category, police_district, weight, geometry.
    """
    if cfg.crime is None:
        raise ValueError("config.crime tanımlı değil; suç katmanı kapalı.")

    interim_dir = cfg.paths.resolved("interim")
    parquet_path = interim_dir / CRIME_PARQUET
    if use_cache and parquet_path.exists():
        logger.info("Önbellekten okunuyor: %s", parquet_path)
        return gpd.read_parquet(parquet_path)

    raw_dir = cfg.paths.resolved("raw") / CRIME_RAW_SUBDIR
    pages = sorted(raw_dir.glob("page_*.json"))
    if not pages:
        raise FileNotFoundError(
            f"Ham suç verisi yok: {raw_dir}. Önce `python -m roadrisk.data.crime`."
        )

    frames = [pd.DataFrame(json.loads(p.read_text())) for p in pages]
    df = pd.concat(frames, ignore_index=True)
    n_before = len(df)

    df = clean_crime(df, cfg)
    logger.info("Temizlik sonrası: %d satır (ham %d)", len(df), n_before)

    geometry = [Point(xy) for xy in zip(df["longitude"], df["latitude"], strict=True)]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")
    gdf.to_parquet(parquet_path)
    logger.info("Parquet'e yazıldı: %s (%d satır)", parquet_path, len(gdf))
    return gdf


def clean_crime(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Ham Socrata satırlarını temizler ve kategori ağırlığı atar (saf fonksiyon).

    load_crime'dan ayrıdır ki birim testleri ağ olmadan çalışabilsin.
    """
    assert cfg.crime is not None  # load_crime garanti eder; tip daraltma

    dt_local_naive = pd.to_datetime(df.get("incident_datetime"), errors="coerce")
    dt_local = dt_local_naive.dt.tz_localize(
        _LOCAL_TZ, ambiguous="NaT", nonexistent="NaT"
    )
    lat = pd.to_numeric(df.get("latitude"), errors="coerce")
    lon = pd.to_numeric(df.get("longitude"), errors="coerce")
    category = df.get("incident_category", pd.Series(dtype=str)).fillna("")

    out = pd.DataFrame(
        {
            "incident_dt_local": dt_local,
            "incident_dt_utc": dt_local.dt.tz_convert("UTC"),
            "hour": dt_local.dt.hour,
            "is_weekend": dt_local.dt.dayofweek >= 5,
            "category": category,
            "police_district": df.get("police_district"),
            "latitude": lat,
            "longitude": lon,
        }
    )

    valid = (
        out["latitude"].notna()
        & out["longitude"].notna()
        & (out["latitude"] != 0)
        & (out["longitude"] != 0)
        & out["incident_dt_local"].notna()
    )
    bbox = cfg.bbox
    in_bbox = (
        (out["latitude"] >= bbox.south)
        & (out["latitude"] <= bbox.north)
        & (out["longitude"] >= bbox.west)
        & (out["longitude"] <= bbox.east)
    )
    local_date = out["incident_dt_local"].dt.date
    in_range = (local_date >= cfg.date_start) & (local_date <= cfg.date_end)
    out = out[valid & in_bbox & in_range].reset_index(drop=True)

    # Kategori ağırlığı: config listesinde olmayanlar indekse girmez (weight=0 düşülür).
    weights = cfg.crime.category_weights
    out["weight"] = out["category"].map(weights).fillna(0.0)
    out = out[out["weight"] > 0].reset_index(drop=True)

    out["hour"] = out["hour"].astype("int64")
    return out


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    config = get_config()
    if config.crime is None:
        logger.warning("config.crime tanımlı değil (bölge: %s) — suç katmanı atlandı.",
                       config.region_name)
        raise SystemExit(0)
    downloaded = download_crime(config)
    crime_gdf = load_crime(config, use_cache=True)
    logger.info("Toplam ağırlıklı olay: %d", len(crime_gdf))
    logger.info(
        "Kategori dağılımı:\n%s", crime_gdf["category"].value_counts().to_string()
    )
    logger.info(
        "Tarih aralığı (UTC): %s .. %s",
        crime_gdf["incident_dt_utc"].min(),
        crime_gdf["incident_dt_utc"].max(),
    )
