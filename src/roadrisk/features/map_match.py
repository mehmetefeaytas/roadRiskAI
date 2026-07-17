"""Faz 2: kaza→segment eşleme (map-matching) ve segment tablosu.

- `build_segments`: OSM grafındaki her kenarı (edge) bir "segment" olarak
  tanımlar ve modelleme için gereken geometri/öznitelikleri çıkarır.
- `match_crashes`: her kazayı en yakın segmente (metrik mesafeyle) bağlar,
  `max_snap_distance_m` üzerindekileri eler ve eşleşme oranını raporlar.

Segment tanımı: OSM kenarları doğrudan segment olarak kullanılır. San Francisco
blokları zaten ~100 m olduğundan uzun kenarları alt-bölme (sub-split) YAPILMAZ;
bu, aynı grafın Faz 7 rota motorunda değişmeden kullanılabilmesini sağlar.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import osmnx as ox
import pandas as pd

from roadrisk.config import Config, get_config
from roadrisk.data import crashes as crashes_mod
from roadrisk.data import roads as roads_mod

if TYPE_CHECKING:
    import geopandas as gpd
    import networkx as nx

logger = logging.getLogger(__name__)

SEGMENTS_PARQUET = "segments.parquet"
MATCHED_CRASHES_PARQUET = "matched_crashes.parquet"


def segment_id(u: int, v: int, key: int) -> str:
    """Kenar (u, v, key) → stabil segment kimliği."""
    return f"{u}_{v}_{key}"


def _to_float(value: object, default: float = float("nan")) -> float:
    """graphml string özniteliğini güvenli float'a çevirir (liste ise ilkini alır)."""
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _first(value: object) -> object:
    """Liste ise ilk elemanı, değilse değeri döndürür."""
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _node_street_counts(graph: nx.MultiDiGraph) -> dict[int, int]:
    """Her düğüm için tekil komşu (cadde) sayısı (undirected)."""
    undirected = graph.to_undirected()
    return {n: undirected.degree(n) for n in undirected.nodes()}


def build_segments(cfg: Config, graph: nx.MultiDiGraph | None = None) -> gpd.GeoDataFrame:
    """Grafın kenarlarından segment GeoDataFrame'i üretir ve processed'e kaydeder.

    Kolonlar: segment_id, u, v, key, highway, length_m, lanes, maxspeed_kph,
    sinuosity, oneway, is_junction, geometry (EPSG:4326).
    """
    graph = graph if graph is not None else roads_mod.load_graph(cfg)
    edges = ox.graph_to_gdfs(graph, nodes=False, edges=True).reset_index()

    street_counts = _node_street_counts(graph)

    edges["segment_id"] = [
        segment_id(u, v, k)
        for u, v, k in zip(edges["u"], edges["v"], edges["key"], strict=True)
    ]
    edges["length_m"] = edges["length"].map(_to_float)
    edges["sinuosity"] = edges["sinuosity"].map(lambda x: _to_float(x, 1.0))
    edges["maxspeed_kph"] = edges["speed_kph"].map(_to_float)
    edges["lanes"] = edges.get("lanes", pd.Series(index=edges.index, dtype="object")).map(
        lambda x: _to_float(_first(x), default=float("nan"))
    )
    edges["highway"] = edges["highway"].map(lambda x: str(_first(x)))
    edges["oneway"] = edges.get("oneway", pd.Series(False, index=edges.index)).astype(bool)
    # junction_degree: uç düğümlerin maks tekil-komşu (cadde) sayısı — kavşak
    # karmaşıklığının sürekli göstergesi. is_junction (4+ yollu gerçek kavşak)
    # SF grid'inde neredeyse sabit olduğundan sürekli değer daha bilgilendirici.
    edges["junction_degree"] = [
        max(street_counts.get(u, 0), street_counts.get(v, 0))
        for u, v in zip(edges["u"], edges["v"], strict=True)
    ]
    edges["is_junction"] = edges["junction_degree"] >= 4

    cols = [
        "segment_id", "u", "v", "key", "highway", "length_m", "lanes",
        "maxspeed_kph", "sinuosity", "oneway", "junction_degree", "is_junction",
        "geometry",
    ]
    segments = edges[cols].copy()

    out_dir = cfg.paths.resolved("processed")
    path = out_dir / SEGMENTS_PARQUET
    segments.to_parquet(path)
    logger.info("Segment tablosu yazıldı: %s (%d segment)", path, len(segments))
    return segments


def match_crashes(
    cfg: Config,
    graph: nx.MultiDiGraph | None = None,
    crashes: gpd.GeoDataFrame | None = None,
) -> gpd.GeoDataFrame:
    """Her kazayı en yakın segmente bağlar (metrik mesafe) ve eşleşenleri döndürür.

    Grafı metrik (UTM) CRS'e projekte ederek `nearest_edges` mesafelerini metre
    cinsinden hesaplar. `max_snap_distance_m` üzerindeki kazalar elenir.
    Sonuç `interim/matched_crashes.parquet`'e yazılır; `segment_id` ve
    `snap_dist_m` kolonları eklenir.
    """
    graph = graph if graph is not None else roads_mod.load_graph(cfg)
    crashes = crashes if crashes is not None else crashes_mod.load_crashes(cfg)

    # Metrik CRS'e projekte et (metre cinsinden mesafe için).
    graph_proj = ox.project_graph(graph)
    proj_crs = graph_proj.graph["crs"]
    crashes_proj = crashes.to_crs(proj_crs)

    xs = crashes_proj.geometry.x.to_numpy()
    ys = crashes_proj.geometry.y.to_numpy()
    edges, dists = ox.distance.nearest_edges(graph_proj, X=xs, Y=ys, return_dist=True)

    matched = crashes.copy()
    matched["segment_id"] = [segment_id(u, v, k) for (u, v, k) in edges]
    matched["snap_dist_m"] = dists

    n_total = len(matched)
    within = matched["snap_dist_m"] <= cfg.max_snap_distance_m
    matched = matched[within].reset_index(drop=True)
    rate = len(matched) / n_total if n_total else 0.0
    logger.info(
        "Map-match: %d/%d kaza <= %.0f m'ye bağlandı (oran %.1f%%)",
        len(matched), n_total, cfg.max_snap_distance_m, 100 * rate,
    )

    path = cfg.paths.resolved("interim") / MATCHED_CRASHES_PARQUET
    matched.to_parquet(path)
    logger.info("Eşleşen kazalar yazıldı: %s", path)
    return matched


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    config = get_config()
    g = roads_mod.load_graph(config)
    segs = build_segments(config, g)
    logger.info(
        "junction_degree dağılımı: %s", segs["junction_degree"].value_counts().to_dict()
    )
    mc = match_crashes(config, g)
    logger.info("Eşleşen kaza: %d, tekil segment: %d", len(mc), mc["segment_id"].nunique())
