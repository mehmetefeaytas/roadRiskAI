"""California CCRS kaza (crash) verisi ingestion modülü.

data.ca.gov üzerindeki eyalet genelindeki (statewide) yıllık CCRS "Crashes"
CSV dosyalarını indirir, `config.yaml`'daki tarih aralığı ve bbox'a göre
filtreler ve tekil bir GeoDataFrame üretir. Sonuç `interim/crashes.parquet`
olarak önbelleğe alınır.

Kullanım:
    uv run python -m roadrisk.data.crashes
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point
from tenacity import retry, stop_after_attempt, wait_exponential

from roadrisk.config import Config, get_config

if TYPE_CHECKING:
    from collections.abc import Iterable

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Sabitler
# --------------------------------------------------------------------------- #

# data.ca.gov CCRS Crashes veri seti kaynak (resource) kimlikleri: yıl -> RID.
_CRASHES_RESOURCE_IDS: dict[int, str] = {
    2019: "2b4c7d03-e684-435e-80da-17935de9499f",
    2020: "a2e0605d-0695-4bce-806d-4d0dda7ace68",
    2021: "d08692e2-6d36-487e-bca0-28cd127a626f",
    2022: "7828780b-117b-455e-9275-986ad3ffde50",
    2023: "436642c0-cd04-4a4c-b45e-564b66437476",
    2024: "f775df59-b89b-4f82-bd3d-8807fa3a22a0",
    2025: "9f4fc839-122d-4595-a146-43bc4ed16f46",
}

_DATASET_ID = "80c6a49d-c6b3-40ba-86d8-379c9741b4be"
_BASE_URL = "https://data.ca.gov/dataset/" + _DATASET_ID + "/resource/"


def _build_url(year: int, rid: str) -> str:
    """CCRS Crashes CSV indirme URL'ini üretir."""
    return _BASE_URL + rid + "/download/crashes_" + str(year) + ".csv"


#: Yıl -> tam indirme URL'i eşlemesi.
CRASHES_CSV_URLS: dict[int, str] = {
    year: _build_url(year, rid) for year, rid in _CRASHES_RESOURCE_IDS.items()
}

#: raw altında ham CSV'lerin tutulduğu alt dizin.
CRASHES_RAW_SUBDIR = "crashes"

#: interim altında önbellek parquet dosyası adı.
CRASHES_PARQUET = "crashes.parquet"

# data.ca.gov 302 redirect'e User-Agent olmadan 403 dönebiliyor.
_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0"}
_LOCAL_TZ = "America/Los_Angeles"
_CRASH_DT_FORMAT = "%m/%d/%Y %I:%M:%S %p"

# Kullanılacak (strip sonrası) ham kolonlar.
_USED_COLUMNS: tuple[str, ...] = (
    "Collision Id",
    "Crash Date Time",
    "Latitude",
    "Longitude",
    "Collision Type Description",
    "Weather 1",
    "Weather 2",
    "Road Condition 1",
    "LightingDescription",
    "NumberInjured",
    "NumberKilled",
    "PrimaryRoad",
    "Day Of Week",
    "City Name",
)


# --------------------------------------------------------------------------- #
# İndirme
# --------------------------------------------------------------------------- #


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    reraise=True,
)
def _download_one(url: str, dest: Path) -> None:
    """Tek bir CSV'yi stream ederek `dest`e yazar (tenacity ile 3 denemeli).

    Yarım kalan dosya bırakmamak için önce `.part` uzantılı geçici dosyaya
    yazar, başarılı olursa hedefe taşır.
    """
    tmp = dest.with_suffix(dest.suffix + ".part")
    logger.info("İndiriliyor: %s -> %s", url, dest.name)
    with requests.get(
        url,
        headers=_HTTP_HEADERS,
        stream=True,
        allow_redirects=True,
        timeout=(30, 300),
    ) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                if chunk:
                    fh.write(chunk)
    tmp.replace(dest)


def download_crashes(cfg: Config) -> list[Path]:
    """`date_start.year..date_end.year` aralığındaki CSV'leri indirir.

    Dosya zaten `raw/crashes/` altında varsa yeniden indirmez (önbellek).
    Her indirme tenacity ile 3 kez, exponential backoff ile denenir ve
    içerik `stream=True` ile parça parça yazılır.

    Args:
        cfg: Aktif konfigürasyon.

    Returns:
        İndirilen veya zaten mevcut olan CSV dosya yollarının listesi
        (yıl sırasına göre).
    """
    raw_dir = cfg.paths.resolved("raw") / CRASHES_RAW_SUBDIR
    raw_dir.mkdir(parents=True, exist_ok=True)

    years = range(cfg.date_start.year, cfg.date_end.year + 1)
    paths: list[Path] = []
    for year in years:
        url = CRASHES_CSV_URLS.get(year)
        if url is None:
            logger.warning("%s yılı için CCRS kaynak kimliği yok, atlanıyor.", year)
            continue
        dest = raw_dir / ("crashes_" + str(year) + ".csv")
        if dest.exists():
            logger.info("Önbellek mevcut, atlanıyor: %s", dest.name)
        else:
            _download_one(url, dest)
        paths.append(dest)
    return paths


# --------------------------------------------------------------------------- #
# Yükleme / dönüştürme
# --------------------------------------------------------------------------- #


def _read_and_normalize(paths: Iterable[Path]) -> pd.DataFrame:
    """Ham CSV'leri okur, kolon adlarını normalize eder ve birleştirir."""
    frames: list[pd.DataFrame] = []
    for path in paths:
        df = pd.read_csv(path, dtype=str, low_memory=False)
        # Kolon adlarında gömülü TAB ve öndeki boşluk var; normalize et.
        df.columns = df.columns.str.strip()
        keep = [c for c in _USED_COLUMNS if c in df.columns]
        frames.append(df[keep])
    if not frames:
        raise FileNotFoundError("Okunacak CCRS CSV bulunamadı.")
    return pd.concat(frames, ignore_index=True)


def _derive_severity(injured: pd.Series, killed: pd.Series) -> pd.Series:
    """NumberKilled/NumberInjured'dan şiddet (severity) sınıfı türetir."""
    severity = pd.Series("pdo", index=injured.index, dtype="object")
    severity[injured > 0] = "injury"
    severity[killed > 0] = "fatal"
    return severity


def load_crashes(cfg: Config, *, use_cache: bool = True) -> gpd.GeoDataFrame:
    """Kaza verisini yükler, temizler ve GeoDataFrame olarak döndürür.

    `interim/crashes.parquet` mevcut ve `use_cache` True ise doğrudan okunur.
    Aksi halde ham CSV'ler okunur, temizlenir, bbox'a göre filtrelenir,
    şiddet sınıfı türetilir ve sonuç parquet'e yazılır.

    Args:
        cfg: Aktif konfigürasyon.
        use_cache: True ise mevcut parquet önbelleği kullanılır.

    Returns:
        WGS84 (EPSG:4326) noktalarından oluşan GeoDataFrame.
    """
    interim_dir = cfg.paths.resolved("interim")
    parquet_path = interim_dir / CRASHES_PARQUET

    if use_cache and parquet_path.exists():
        logger.info("Önbellekten okunuyor: %s", parquet_path)
        return gpd.read_parquet(parquet_path)

    raw_dir = cfg.paths.resolved("raw") / CRASHES_RAW_SUBDIR
    years = range(cfg.date_start.year, cfg.date_end.year + 1)
    csv_paths = [
        raw_dir / ("crashes_" + str(year) + ".csv")
        for year in years
        if (raw_dir / ("crashes_" + str(year) + ".csv")).exists()
    ]

    df = _read_and_normalize(csv_paths)
    n_before = len(df)
    logger.info("Ham satır sayısı (birleştirilmiş): %d", n_before)

    # Tarih/saat: yerel saat → tz-aware America/Los_Angeles, ayrıca UTC.
    dt_naive = pd.to_datetime(
        df["Crash Date Time"], format=_CRASH_DT_FORMAT, errors="coerce"
    )
    crash_dt_local = dt_naive.dt.tz_localize(
        _LOCAL_TZ, ambiguous="NaT", nonexistent="NaT"
    )
    crash_dt_utc = crash_dt_local.dt.tz_convert("UTC")

    # Koordinatlar: float; boş/0 olanları at.
    lat = pd.to_numeric(df["Latitude"], errors="coerce")
    lon = pd.to_numeric(df["Longitude"], errors="coerce")

    injured = pd.to_numeric(df["NumberInjured"], errors="coerce").fillna(0).astype(int)
    killed = pd.to_numeric(df["NumberKilled"], errors="coerce").fillna(0).astype(int)

    out = pd.DataFrame(
        {
            "collision_id": df.get("Collision Id"),
            "crash_dt_utc": crash_dt_utc,
            "crash_dt_local": crash_dt_local,
            "hour": crash_dt_local.dt.hour,
            "day_of_week": df.get("Day Of Week"),
            "latitude": lat,
            "longitude": lon,
            "collision_type": df.get("Collision Type Description"),
            "weather_1": df.get("Weather 1"),
            "weather_2": df.get("Weather 2"),
            "road_condition_1": df.get("Road Condition 1"),
            "lighting": df.get("LightingDescription"),
            "number_injured": injured,
            "number_killed": killed,
            "severity": _derive_severity(injured, killed),
            "primary_road": df.get("PrimaryRoad"),
            "city_name": df.get("City Name"),
        }
    )

    # Geçersiz koordinat / zaman filtresi.
    valid = (
        out["latitude"].notna()
        & out["longitude"].notna()
        & (out["latitude"] != 0)
        & (out["longitude"] != 0)
        & out["crash_dt_utc"].notna()
    )
    out = out[valid]

    # bbox filtresi (WGS84).
    bbox = cfg.bbox
    in_bbox = (
        (out["latitude"] >= bbox.south)
        & (out["latitude"] <= bbox.north)
        & (out["longitude"] >= bbox.west)
        & (out["longitude"] <= bbox.east)
    )
    out = out[in_bbox]

    # Tarih aralığı filtresi (yerel tarih, date_end dahil). CCRS yıl-CSV'leri tam
    # yılı içerdiğinden, config aralığı yıl sınırlarından farklıysa burada budanır.
    local_date = out["crash_dt_local"].dt.date
    in_range = (local_date >= cfg.date_start) & (local_date <= cfg.date_end)
    out = out[in_range].reset_index(drop=True)
    n_after = len(out)
    logger.info(
        "bbox + tarih filtresi sonrası satır sayısı: %d (öncesi %d)", n_after, n_before
    )

    # hour'u tam sayıya çevir.
    out["hour"] = out["hour"].astype("int64")

    geometry = [Point(xy) for xy in zip(out["longitude"], out["latitude"], strict=True)]
    gdf = gpd.GeoDataFrame(out, geometry=geometry, crs="EPSG:4326")

    gdf.to_parquet(parquet_path)
    logger.info("Parquet'e yazıldı: %s (%d satır)", parquet_path, len(gdf))
    return gdf


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _log_summary(gdf: gpd.GeoDataFrame, downloaded: list[Path]) -> None:
    """CLI için özet istatistikleri loglar."""
    logger.info("İndirilen/mevcut dosyalar: %s", [p.name for p in downloaded])
    logger.info("Toplam kaza (bbox sonrası): %d", len(gdf))
    logger.info("Şiddet dağılımı:\n%s", gdf["severity"].value_counts().to_string())
    if len(gdf):
        logger.info(
            "Tarih aralığı (UTC): %s .. %s",
            gdf["crash_dt_utc"].min(),
            gdf["crash_dt_utc"].max(),
        )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    config = get_config()
    downloaded_paths = download_crashes(config)
    crashes_gdf = load_crashes(config, use_cache=True)
    _log_summary(crashes_gdf, downloaded_paths)
