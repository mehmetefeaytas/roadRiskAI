"""Yol bağlamı (POI/context) öznitelikleri — OSM'den, segment başına statik.

Üretilen öznitelikler (hepsi gerçek OSM verisinden; hiçbiri üretilmez):
    * ``dist_school_m``   — en yakın okula mesafe (2000 m'de kırpılır).
    * ``n_nightlife_250m``— 250 m içindeki bar/pub/gece kulübü sayısı.
    * ``has_signal``      — segmentin uç düğümlerinden biri sinyalizasyonlu mu
                            (OSM ``highway=traffic_signals``).
    * ``lit``             — yol aydınlatma etiketi: ``yes | no | unknown``.
                            OSM ``lit`` kapsamı eksiktir; etiketsiz yollar
                            DÜRÜSTÇE ``unknown`` bırakılır (uydurulmaz).

Bu öznitelikler statiktir (zamana bağlı değil); hem eğitim tablosuna hem
serving'e AYNI ``_add_poi`` fonksiyonuyla eklenir (parite garantisi).
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from roadrisk.config import Config, get_config

logger = logging.getLogger(__name__)

POI_PARQUET = "poi_features.parquet"
_METRIC_CRS = "EPSG:32610"

_SCHOOL_TAGS = {"amenity": ["school", "kindergarten", "college", "university"]}
_NIGHTLIFE_TAGS = {"amenity": ["bar", "pub", "nightclub", "biergarten"]}
_SCHOOL_CAP_M = 2000.0
_NIGHTLIFE_RADIUS_M = 250.0
_LIT_MATCH_M = 20.0  # segment centroid'i lit-etiketli yola bu kadar yakınsa eşle


def _fetch_features(cfg: Config, tags: dict, name: str):
    """OSM feature'larını çeker ve raw/poi altına önbellekler."""
    import geopandas as gpd
    import osmnx as ox

    raw_dir = cfg.paths.resolved("raw") / "poi"
    raw_dir.mkdir(parents=True, exist_ok=True)
    cache = raw_dir / f"{name}.parquet"
    if cache.exists():
        return gpd.read_parquet(cache)
    bbox = (cfg.bbox.west, cfg.bbox.south, cfg.bbox.east, cfg.bbox.north)
    gdf = ox.features.features_from_bbox(bbox, tags)
    # Yalnızca geometri + eşlemede kullanılan etiket kolonları saklanır.
    keep = [c for c in gdf.columns if c in {"geometry", "amenity", "lit"}]
    gdf = gdf[keep].reset_index(drop=True)
    gdf.to_parquet(cache)
    logger.info("OSM %s: %d öğe (önbelleğe yazıldı).", name, len(gdf))
    return gdf


def _xy(gdf, crs: str = _METRIC_CRS) -> np.ndarray:
    """GeoDataFrame'in metrik CRS'te temsilî nokta koordinatları (N×2)."""
    pts = gdf.geometry.to_crs(crs)
    rep = pts.representative_point()
    return np.column_stack([rep.x.to_numpy(), rep.y.to_numpy()])


def build_poi_features(cfg: Config | None = None) -> pd.DataFrame:
    """Segment başına POI/context özniteliklerini üretir ve parquet'e yazar."""
    import geopandas as gpd

    from roadrisk.data import roads
    from roadrisk.features import map_match

    cfg = cfg or get_config()
    seg_path = cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    segments = gpd.read_parquet(seg_path)
    seg_xy = _xy(segments)

    # Okul mesafesi.
    schools = _fetch_features(cfg, _SCHOOL_TAGS, "schools")
    if len(schools):
        tree = cKDTree(_xy(schools))
        dist, _ = tree.query(seg_xy)
        dist_school = np.minimum(dist, _SCHOOL_CAP_M)
    else:  # pragma: no cover - SF'te boş dönmez
        dist_school = np.full(len(segments), _SCHOOL_CAP_M)

    # Gece hayatı yoğunluğu (250 m).
    nightlife = _fetch_features(cfg, _NIGHTLIFE_TAGS, "nightlife")
    if len(nightlife):
        tree = cKDTree(_xy(nightlife))
        n_nightlife = np.array(
            [len(i) for i in tree.query_ball_point(seg_xy, r=_NIGHTLIFE_RADIUS_M)]
        )
    else:  # pragma: no cover
        n_nightlife = np.zeros(len(segments), dtype=int)

    # Sinyalizasyon: uç düğüm highway=traffic_signals mı?
    graph = roads.load_graph(cfg)
    signal_nodes = {
        n for n, d in graph.nodes(data=True) if d.get("highway") == "traffic_signals"
    }
    has_signal = (
        segments["u"].isin(signal_nodes) | segments["v"].isin(signal_nodes)
    ).astype(int)

    # Aydınlatma (lit): etiketli yollara yakınlık eşlemesi; eşleşmeyen 'unknown'.
    lit = _lit_labels(cfg, segments, seg_xy)

    out = pd.DataFrame(
        {
            "segment_id": segments["segment_id"],
            "dist_school_m": np.round(dist_school, 1),
            "n_nightlife_250m": n_nightlife.astype(int),
            "has_signal": has_signal.to_numpy(),
            "lit": lit,
        }
    )
    path = cfg.paths.resolved("processed") / POI_PARQUET
    out.to_parquet(path)
    logger.info(
        "POI öznitelikleri yazıldı: %s (%d segment). lit dağılımı: %s",
        path, len(out), out["lit"].value_counts().to_dict(),
    )
    return out


def _lit_labels(cfg: Config, segments, seg_xy: np.ndarray) -> np.ndarray:
    """OSM ``lit`` etiketli yolları segmentlere eşler (yes/no/unknown)."""
    try:
        lit_ways = _fetch_features(cfg, {"lit": True}, "lit_ways")
    except Exception:  # noqa: BLE001 - Overpass hatasında dürüstçe unknown
        logger.exception("lit etiketi çekilemedi; tüm segmentler 'unknown'.")
        return np.full(len(segments), "unknown", dtype=object)
    if not len(lit_ways) or "lit" not in lit_ways.columns:
        return np.full(len(segments), "unknown", dtype=object)

    vals = lit_ways["lit"].astype(str).str.lower()
    lit_ways = lit_ways[vals.isin(["yes", "no"])]
    if not len(lit_ways):
        return np.full(len(segments), "unknown", dtype=object)
    tree = cKDTree(_xy(lit_ways))
    dist, idx = tree.query(seg_xy)
    labels = lit_ways["lit"].astype(str).str.lower().to_numpy()[idx]
    out = np.where(dist <= _LIT_MATCH_M, labels, "unknown")
    return out.astype(object)


def _add_poi(df: pd.DataFrame, poi: pd.DataFrame) -> pd.DataFrame:
    """POI özniteliklerini segment_id üzerinden ekler (eğitim=serving paritesi)."""
    out = df.merge(poi, on="segment_id", how="left")
    out["dist_school_m"] = out["dist_school_m"].fillna(_SCHOOL_CAP_M)
    out["n_nightlife_250m"] = out["n_nightlife_250m"].fillna(0).astype(int)
    out["has_signal"] = out["has_signal"].fillna(0).astype(int)
    out["lit"] = out["lit"].fillna("unknown")
    return out


def load_poi(cfg: Config | None = None) -> pd.DataFrame:
    """processed/poi_features.parquet'i yükler (yoksa üretir)."""
    cfg = cfg or get_config()
    path = cfg.paths.resolved("processed") / POI_PARQUET
    if path.exists():
        return pd.read_parquet(path)
    logger.info("POI parquet yok; üretiliyor...")
    return build_poi_features(cfg)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    poi = build_poi_features()
    logger.info("Özet:\n%s", poi.describe(include="all").to_string())
