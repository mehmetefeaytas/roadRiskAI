"""Trafik hacmi (exposure) — Caltrans PeMS istasyon verisinden, GERÇEK VERİ.

Kaynak: PeMS Data Clearinghouse (pems.dot.ca.gov, ücretsiz hesap gerekir —
indirme adımları README'de). District 4 (Bay Area) saatlik istasyon akışları
(4 temsili ay: 2022 Şub/May/Ağu/Kas) + istasyon metadata'sı `data/raw/pems/`
altında beklenir.

Yöntem ve DÜRÜSTLÜK notu:
    PeMS istasyonları neredeyse yalnız OTOYOLLARDADIR. Bu yüzden:
    * Otoyol segmentleri (motorway/trunk + link'leri): ≤ `_MATCH_RADIUS_M`
      içindeki en yakın istasyonun saat-of-day × haftaiçi/haftasonu ORTALAMA
      akış profili → `source="pems_station"` (gerçek ölçüm ortalaması).
    * Diğer şehir içi segmentler: istasyon ağının ortalama profil ŞEKLİ,
      yol-sınıfı ölçek katsayısıyla çarpılır → `source="class_profile"`.
      Bu KABA BİR TAHMİNDİR: katsayılar (aşağıda `_CLASS_SCALE`) tipik göreli
      hacim varsayımlarıdır, ölçüm değildir. API/UI ve README bunu açıkça
      "kaba tahmin" olarak etiketler. Ölçülmüş değer UYDURULMAZ; `source`
      kolonu her satırda hangi yöntemin kullanıldığını söyler.
"""

from __future__ import annotations

import gzip
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from roadrisk.config import Config, get_config

logger = logging.getLogger(__name__)

PEMS_RAW_SUBDIR = "pems"
EXPOSURE_PARQUET = "exposure.parquet"
_METRIC_CRS = "EPSG:32610"
_MATCH_RADIUS_M = 500.0

#: Otoyol segmenti sayılan OSM highway sınıfları (istasyon eşleşmesine aday).
_FREEWAY_CLASSES = {"motorway", "motorway_link", "trunk", "trunk_link"}

#: Yol sınıfı → otoyol-ortalamasına göre KABA göreli hacim katsayısı.
#: Ölçüm DEĞİL, açıkça etiketli varsayımdır (tipik şehir hiyerarşisi oranları).
_CLASS_SCALE: dict[str, float] = {
    "motorway": 1.0, "motorway_link": 0.5, "trunk": 0.6, "trunk_link": 0.35,
    "primary": 0.35, "primary_link": 0.25, "secondary": 0.20,
    "secondary_link": 0.15, "tertiary": 0.12, "tertiary_link": 0.10,
    "unclassified": 0.06, "residential": 0.04, "living_street": 0.02,
    "service": 0.02,
}
_DEFAULT_SCALE = 0.05

# station_hour dosya kolonları (başlıksız): 0=ts, 1=station, 9=total_flow.
_TS_COL, _STATION_COL, _FLOW_COL = 0, 1, 9


def _station_meta(raw_dir: Path, cfg: Config) -> pd.DataFrame:
    """İstasyon metadata'sını okur, bbox + ML (mainline) filtreler."""
    metas = sorted(raw_dir.glob("d04_text_meta_*.txt"))
    if not metas:
        raise FileNotFoundError(
            f"PeMS metadata yok: {raw_dir}. README'deki indirme adımına bakın."
        )
    meta = pd.read_csv(metas[-1], sep="\t")
    meta = meta[meta["Type"] == "ML"]
    meta = meta.dropna(subset=["Latitude", "Longitude"])
    b = cfg.bbox
    meta = meta[
        (meta["Latitude"] >= b.south) & (meta["Latitude"] <= b.north)
        & (meta["Longitude"] >= b.west) & (meta["Longitude"] <= b.east)
    ]
    return meta.reset_index(drop=True)


def _station_profiles(raw_dir: Path, station_ids: set[int]) -> pd.DataFrame:
    """Aylık gz dosyalarından istasyon × saat × haftaiçi/sonu ortalama akış."""
    files = sorted(raw_dir.glob("d04_text_station_hour_*.txt.gz"))
    if not files:
        raise FileNotFoundError(f"PeMS station_hour dosyası yok: {raw_dir}.")
    frames: list[pd.DataFrame] = []
    for path in files:
        logger.info("PeMS okunuyor: %s", path.name)
        with gzip.open(path, "rt") as fh:
            df = pd.read_csv(
                fh, header=None, usecols=[_TS_COL, _STATION_COL, _FLOW_COL],
                names=["ts", "station", "total_flow"],
            )
        df = df[df["station"].isin(station_ids)]
        df["ts"] = pd.to_datetime(df["ts"], format="%m/%d/%Y %H:%M:%S")
        frames.append(df)
    allf = pd.concat(frames, ignore_index=True).dropna(subset=["total_flow"])
    allf["hour"] = allf["ts"].dt.hour
    allf["is_weekend"] = (allf["ts"].dt.dayofweek >= 5).astype(int)
    prof = (
        allf.groupby(["station", "hour", "is_weekend"], as_index=False)["total_flow"]
        .mean()
        .rename(columns={"total_flow": "mean_flow"})
    )
    return prof


def build_exposure(cfg: Config | None = None) -> pd.DataFrame:
    """Segment × saat × haftaiçi/sonu tahmini hacim tablosunu üretir.

    Çıktı kolonları: segment_id, hour, is_weekend, est_hourly_volume, source.
    `source`: "pems_station" (≤500 m istasyon ortalaması) | "class_profile"
    (yol-sınıfı ölçekli ağ ortalaması — KABA TAHMİN, etiketli).
    """
    import geopandas as gpd

    from roadrisk.features import map_match

    cfg = cfg or get_config()
    raw_dir = cfg.paths.resolved("raw") / PEMS_RAW_SUBDIR

    meta = _station_meta(raw_dir, cfg)
    logger.info("SF bbox içindeki ML istasyonları: %d", len(meta))
    prof = _station_profiles(raw_dir, set(meta["ID"]))

    segments = gpd.read_parquet(
        cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    )
    cen = segments.geometry.to_crs(_METRIC_CRS).centroid
    seg_xy = np.column_stack([cen.x.to_numpy(), cen.y.to_numpy()])

    # İstasyon koordinatları (metrik).
    st = gpd.GeoDataFrame(
        meta,
        geometry=gpd.points_from_xy(meta["Longitude"], meta["Latitude"]),
        crs="EPSG:4326",
    ).to_crs(_METRIC_CRS)
    st_xy = np.column_stack([st.geometry.x.to_numpy(), st.geometry.y.to_numpy()])
    tree = cKDTree(st_xy)
    dist, idx = tree.query(seg_xy)
    nearest_station = meta["ID"].to_numpy()[idx]

    is_freeway = segments["highway"].isin(_FREEWAY_CLASSES).to_numpy()
    matched = is_freeway & (dist <= _MATCH_RADIUS_M)
    logger.info(
        "İstasyona eşlenen otoyol segmenti: %d / %d (toplam %d segment)",
        int(matched.sum()), int(is_freeway.sum()), len(segments),
    )

    # Ağ-ortalama profil şekli (tüm istasyonların ortalaması).
    net_prof = (
        prof.groupby(["hour", "is_weekend"], as_index=False)["mean_flow"].mean()
    )

    grid = pd.MultiIndex.from_product(
        [segments["segment_id"], range(24), (0, 1)],
        names=["segment_id", "hour", "is_weekend"],
    ).to_frame(index=False)

    seg_info = pd.DataFrame(
        {
            "segment_id": segments["segment_id"],
            "highway": segments["highway"].astype(str),
            "matched_station": np.where(matched, nearest_station, -1),
        }
    )
    grid = grid.merge(seg_info, on="segment_id", how="left")

    # 1) İstasyon eşleşmeli segmentler: gerçek istasyon profili.
    grid = grid.merge(
        prof.rename(columns={"station": "matched_station", "mean_flow": "station_flow"}),
        on=["matched_station", "hour", "is_weekend"],
        how="left",
    )
    # 2) Sınıf-profili: ağ ortalama şekli × sınıf katsayısı (kaba tahmin).
    grid = grid.merge(
        net_prof.rename(columns={"mean_flow": "net_flow"}),
        on=["hour", "is_weekend"], how="left",
    )
    scale = grid["highway"].map(_CLASS_SCALE).fillna(_DEFAULT_SCALE)
    class_est = grid["net_flow"] * scale

    use_station = grid["station_flow"].notna()
    grid["est_hourly_volume"] = np.where(
        use_station, grid["station_flow"], class_est
    ).round(1)
    grid["source"] = np.where(use_station, "pems_station", "class_profile")

    out = grid[["segment_id", "hour", "is_weekend", "est_hourly_volume", "source"]]
    path = cfg.paths.resolved("processed") / EXPOSURE_PARQUET
    out.to_parquet(path)
    logger.info(
        "Exposure yazıldı: %s (%d satır; pems_station=%d, class_profile=%d)",
        path, len(out), int(use_station.sum()), int((~use_station).sum()),
    )
    return out


def load_exposure(cfg: Config | None = None) -> pd.DataFrame | None:
    """processed/exposure.parquet'i yükler; yoksa None (katman kapalı)."""
    cfg = cfg or get_config()
    path = cfg.paths.resolved("processed") / EXPOSURE_PARQUET
    if not path.exists():
        logger.warning("Exposure parquet yok (%s); hacim özniteliği eklenmeyecek.", path)
        return None
    return pd.read_parquet(path)


def _add_exposure(df: pd.DataFrame, exposure: pd.DataFrame | None) -> pd.DataFrame:
    """`est_hourly_volume` özniteliğini (segment, saat, haftaiçi/sonu) ile ekler.

    `exposure` None ise kolon hiç eklenmez (etiketli config-off davranışı;
    sahte hacim üretilmez). Eğitim ve serving AYNI fonksiyonu kullanır (parite).
    """
    if exposure is None:
        return df
    key = exposure[["segment_id", "hour", "is_weekend", "est_hourly_volume"]]
    return df.merge(key, on=["segment_id", "hour", "is_weekend"], how="left")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    exp = build_exposure()
    sample = exp[exp["source"] == "pems_station"]
    logger.info(
        "İstasyon-eşleşmeli örnek (saat 8 vs 3, hafta içi):\n%s",
        sample[(sample["hour"].isin([3, 8])) & (sample["is_weekend"] == 0)]
        .groupby("hour")["est_hourly_volume"].mean().to_string(),
    )
