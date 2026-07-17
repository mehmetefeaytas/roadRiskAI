"""OSM yol ağı ingestion ve zenginleştirme.

`osmnx` (2.0.x) ile sürülebilir yol ağını indirir, kenar (edge) özniteliklerini
risk modeli için zenginleştirir (hız, seyahat süresi, virajlılık) ve grafı
`data/interim/road_graph.graphml` içine kaydeder.

osmnx 2.0 API notları (1.x'ten farklı):
    - ``ox.graph_from_place(query, *, network_type=...)``
    - ``ox.graph_from_bbox(bbox, *, network_type=...)`` burada ``bbox`` bir
      ``(left, bottom, right, top)`` = ``(west, south, east, north)`` demetidir
      (koordinatlar WGS84/EPSG:4326, projeksiyonsuz).
    - ``ox.add_edge_speeds`` / ``ox.add_edge_travel_times`` üst seviyededir.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import osmnx as ox

from roadrisk.config import Config, get_config

if TYPE_CHECKING:  # pragma: no cover - yalnızca tip denetimi için
    import geopandas as gpd
    import networkx as nx

logger = logging.getLogger(__name__)

# interim dizini altındaki kalıcı graf dosyası.
ROAD_GRAPH_FILE = "road_graph.graphml"

# maxspeed etiketi olmayan kenarlar için highway tipine göre makul km/s hızlar.
HWY_SPEEDS_KMH: dict[str, float] = {
    "motorway": 100.0,
    "motorway_link": 60.0,
    "trunk": 80.0,
    "trunk_link": 50.0,
    "primary": 65.0,
    "primary_link": 45.0,
    "secondary": 55.0,
    "secondary_link": 40.0,
    "tertiary": 45.0,
    "tertiary_link": 35.0,
    "unclassified": 40.0,
    "residential": 30.0,
    "living_street": 15.0,
    "service": 20.0,
    "road": 40.0,
}
# Hiçbir bilgi yoksa kullanılacak nihai varsayılan hız (km/s).
DEFAULT_SPEED_KMH = 40.0

# Ham OSM etiketleri: liste gelirse ilk (normalize edilmiş) değere indirgenir.
_RAW_EDGE_TAGS = ("highway", "lanes", "maxspeed", "oneway")


def _first(value: Any) -> Any:
    """Liste/demet gelirse ilk elemanı, aksi halde değerin kendisini döndürür."""
    if isinstance(value, list | tuple):
        return value[0] if value else None
    return value


def _enrich_edges(graph: nx.MultiDiGraph) -> None:
    """Kenar özniteliklerini yerinde zenginleştirir.

    Eklenen/normalize edilen alanlar:
        - ``length``: osmnx tarafından zaten eklenir (metre).
        - ``highway``, ``lanes``, ``maxspeed``, ``oneway``: ham OSM etiketleri,
          liste gelirse ilk değere indirgenir.
        - ``speed_kph`` / ``travel_time``: maxspeed'den (yoksa highway tipine
          göre) türetilir. ``travel_time`` saniye cinsindendir.
        - ``sinuosity``: kenar uzunluğu / (u, v) düğümleri arası düz-çizgi
          (büyük-daire) mesafe oranı; düz-çizgi 0 ise 1.0, her zaman >= 1.0.
    """
    # 1) Hız ve seyahat süresi: osmnx yardımcıları maxspeed etiketini okur,
    #    yoksa HWY_SPEEDS_KMH ile highway tipinden, o da yoksa fallback ile
    #    doldurur. add_edge_travel_times: travel_time = length / speed (saniye).
    ox.add_edge_speeds(graph, hwy_speeds=HWY_SPEEDS_KMH, fallback=DEFAULT_SPEED_KMH)
    ox.add_edge_travel_times(graph)

    nodes = graph.nodes
    for u, v, data in graph.edges(data=True):
        # Ham OSM etiketlerini normalize et (liste -> ilk eleman).
        for tag in _RAW_EDGE_TAGS:
            if tag in data:
                data[tag] = _first(data[tag])

        # Virajlılık proxy'si: geometrik uzunluk / düz-çizgi mesafe.
        length_m = data.get("length")
        u_node, v_node = nodes[u], nodes[v]
        straight_m = ox.distance.great_circle(
            u_node["y"], u_node["x"], v_node["y"], v_node["x"]
        )
        if length_m is None or straight_m is None or straight_m <= 0:
            data["sinuosity"] = 1.0
        else:
            data["sinuosity"] = max(float(length_m) / float(straight_m), 1.0)


def build_graph(cfg: Config) -> nx.MultiDiGraph:
    """osmnx ile sürülebilir yol ağını indirir, zenginleştirir ve kaydeder.

    Önce ``cfg.place`` ile ``graph_from_place`` denenir; ``place`` yoksa veya
    çözülemezse ``cfg.bbox`` ile ``graph_from_bbox``'a düşülür. İndirme sonrası
    kenar öznitelikleri :func:`_enrich_edges` ile zenginleştirilir ve graf
    ``data/interim/road_graph.graphml`` içine yazılır.

    Args:
        cfg: Yer/bbox ve ağ tipini içeren doğrulanmış konfigürasyon.

    Returns:
        Zenginleştirilmiş ``networkx.MultiDiGraph``.
    """
    graph: nx.MultiDiGraph | None = None

    if cfg.place:
        try:
            logger.info("graph_from_place deneniyor: %r", cfg.place)
            graph = ox.graph_from_place(cfg.place, network_type=cfg.network_type)
        except Exception as exc:  # noqa: BLE001 - bbox'a düşmek için geniş yakala
            logger.warning(
                "graph_from_place başarısız (%s); bbox'a düşülüyor.", exc
            )

    if graph is None:
        bb = cfg.bbox
        # osmnx 2.0: bbox = (left, bottom, right, top) = (west, south, east, north)
        bbox = (bb.west, bb.south, bb.east, bb.north)
        logger.info("graph_from_bbox kullanılıyor: %s", bbox)
        graph = ox.graph_from_bbox(bbox, network_type=cfg.network_type)

    _enrich_edges(graph)

    out_path = cfg.paths.resolved("interim") / ROAD_GRAPH_FILE
    ox.save_graphml(graph, out_path)
    logger.info(
        "Yol grafı kaydedildi: %s (%d düğüm, %d kenar)",
        out_path,
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def load_graph(cfg: Config) -> nx.MultiDiGraph:
    """Kayıtlı grafı okur; yoksa :func:`build_graph` ile yeniden kurar.

    Args:
        cfg: Konfigürasyon (yol/dizin çözümü için).

    Returns:
        ``networkx.MultiDiGraph``.
    """
    graph_path = cfg.paths.resolved("interim") / ROAD_GRAPH_FILE
    if not graph_path.exists():
        logger.info("Kayıtlı graf yok (%s); yeniden kuruluyor.", graph_path)
        return build_graph(cfg)
    logger.info("Yol grafı yükleniyor: %s", graph_path)
    return ox.load_graphml(graph_path)


def edges_gdf(cfg: Config) -> gpd.GeoDataFrame:
    """Grafı yükleyip kenar GeoDataFrame'ini döndürür.

    Args:
        cfg: Konfigürasyon.

    Returns:
        Index'i ``(u, v, key)`` olan, ``geometry`` sütunu içeren ve CRS'i
        EPSG:4326 olan kenar ``geopandas.GeoDataFrame``'i.
    """
    graph = load_graph(cfg)
    edges = ox.graph_to_gdfs(graph, nodes=False, edges=True)
    return edges


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _cfg = get_config()
    _graph = build_graph(_cfg)
    logger.info(
        "Kurulan graf: %d düğüm, %d kenar",
        _graph.number_of_nodes(),
        _graph.number_of_edges(),
    )
    _sample = next(iter(_graph.edges(data=True)), None)
    if _sample is not None:
        logger.info("Örnek kenar öznitelik anahtarları: %s", sorted(_sample[2].keys()))
