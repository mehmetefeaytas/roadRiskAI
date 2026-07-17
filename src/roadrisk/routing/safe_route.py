"""Faz 7: risk-ağırlıklı güvenli rota motoru.

Yol grafındaki her kenara (edge) tahmini risk skoru işlenir ve iki farklı
ağırlıkla en kısa yol hesaplanır:

    * ``w_fast`` = ``travel_time`` (saniye) — yalnızca süreyi minimize eder.
    * ``w_safe`` = ``travel_time * (1 + lambda * risk_norm)`` — süre ile riski
      birlikte cezalandırır; ``risk_norm = risk_score / 100`` ve ``lambda >= 0``.

``lambda = 0`` iken ``w_safe == w_fast`` olur (en güvenli = en hızlı). ``lambda``
büyüdükçe riskli kenarlar orantılı olarak daha "pahalı" hale gelir, dolayısıyla
en güvenli rota bunlardan kaçınır.

Grafın kenarlarındaki ``segment_id`` (``u_v_key``) anahtarı ile
:class:`~roadrisk.models.predict.RiskService` skorlarına erişilir; grafın
segment tanımı Faz 2 ile birebir aynıdır, bu yüzden ek eşleme gerekmez.

Not (koordinat sırası): Dönüş sözlüğündeki ``coordinates`` alanı ``[lat, lng]``
sırasındadır (Leaflet ``L.polyline`` için hazır). Bu, GeoJSON'ın ``[lng, lat]``
konvansiyonunun TERSİDİR; GeoJSON'a çevirirken her çifti ters çevirmek gerekir.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import networkx as nx

from roadrisk.data import roads
from roadrisk.features.map_match import segment_id
from roadrisk.models.predict import RiskService

if TYPE_CHECKING:  # pragma: no cover - yalnızca tip denetimi için
    import pandas as pd

logger = logging.getLogger(__name__)


def _blend_weight(travel_time: float, risk_score: float, lam: float) -> float:
    """Süre + risk harman ağırlığı: ``travel_time * (1 + lam * risk/100)``.

    Args:
        travel_time: Kenarı geçme süresi (saniye).
        risk_score: 0–100 arası risk skoru.
        lam: Risk ceza ağırlığı (``>= 0``). ``0`` ise ağırlık = ``travel_time``.

    Returns:
        Harmanlanmış (blend) kenar ağırlığı. ``risk_score`` arttıkça (``lam > 0``
        için) monoton artar.
    """
    return float(travel_time) * (1.0 + lam * (float(risk_score) / 100.0))


def annotate_risk(graph: nx.MultiDiGraph, svc: RiskService, t: pd.Timestamp) -> None:
    """Verilen grafın her kenarına risk skoru ve iki ağırlığı YERİNDE işler.

    Her kenara eklenen öznitelikler:
        * ``risk_score``: ``svc.risk_by_segment(t)`` sözlüğünden ``segment_id``
          ile alınan 0–100 skor (segment eşleşmezse 0).
        * ``w_fast``: ``travel_time`` (saniye) — en hızlı rota ağırlığı.
        * ``w_safe``: ``svc.cfg.lambda_risk`` ile harmanlanmış ağırlık — en
          güvenli rota için varsayılan. Farklı bir ``lambda`` gerekiyorsa
          :func:`compute_routes` bu alanı yeniden hesaplar.

    Not: Fonksiyon grafı KOPYALAMAZ; verilen grafı doğrudan değiştirir. Aynı
    grafı tekrar kullanacaksanız çağırmadan önce kopyalayın.

    Args:
        graph: Kenarlarında ``travel_time`` bulunan yol grafı.
        svc: Yüklenmiş risk skorlama servisi.
        t: Skorlamanın yapılacağı zaman damgası (tz-aware önerilir).
    """
    risk_map = svc.risk_by_segment(t)
    lam = float(svc.cfg.lambda_risk)
    missing = 0
    for u, v, key, data in graph.edges(keys=True, data=True):
        sid = segment_id(u, v, key)
        risk = risk_map.get(sid)
        if risk is None:
            missing += 1
            risk = 0
        travel_time = float(data.get("travel_time", 0.0))
        data["risk_score"] = int(risk)
        data["w_fast"] = travel_time
        data["w_safe"] = _blend_weight(travel_time, risk, lam)
    if missing:
        logger.warning(
            "%d/%d kenar için risk skoru bulunamadı; risk=0 kullanıldı.",
            missing,
            graph.number_of_edges(),
        )


def _set_safe_weight(graph: nx.MultiDiGraph, lam: float) -> None:
    """Tüm kenarların ``w_safe`` alanını verilen ``lam`` ile yeniden hesaplar."""
    for _u, _v, data in graph.edges(data=True):
        data["w_safe"] = _blend_weight(
            data.get("travel_time", 0.0), data.get("risk_score", 0), lam
        )


def _edge_coords(graph: nx.MultiDiGraph, u: int, v: int, data: dict) -> list[list[float]]:
    """Bir kenarın geometrisini ``u -> v`` yönünde ``[lat, lng]`` listesi olarak döner.

    Geometri yoksa uç düğüm koordinatlarından düz çizgi kurulur. Geometri ters
    yönde saklanmışsa (başlangıcı ``v`` düğümüne daha yakınsa) ters çevrilir.
    """
    geom = data.get("geometry")
    if geom is not None and hasattr(geom, "coords"):
        pts = [(float(x), float(y)) for x, y in geom.coords]  # (lng, lat)
    else:
        u_node, v_node = graph.nodes[u], graph.nodes[v]
        pts = [
            (float(u_node["x"]), float(u_node["y"])),
            (float(v_node["x"]), float(v_node["y"])),
        ]
    # Geometriyi u -> v yönüne hizala (graphml bazen ters saklar).
    u_node = graph.nodes[u]
    ux, uy = float(u_node["x"]), float(u_node["y"])
    d_start = (pts[0][0] - ux) ** 2 + (pts[0][1] - uy) ** 2
    d_end = (pts[-1][0] - ux) ** 2 + (pts[-1][1] - uy) ** 2
    if d_end < d_start:
        pts = list(reversed(pts))
    return [[lat, lng] for lng, lat in pts]


def _min_edge(graph: nx.MultiDiGraph, u: int, v: int, weight: str) -> tuple[int, dict]:
    """``u -> v`` arasındaki paralel kenarlardan ``weight``'i en küçük olanı döner."""
    best_key, best_data, best_w = None, None, float("inf")
    for key, data in graph[u][v].items():
        w = float(data.get(weight, float("inf")))
        if w < best_w:
            best_key, best_data, best_w = key, data, w
    assert best_data is not None  # yol var ise en az bir kenar vardır
    return best_key, best_data


def _summarize_path(
    graph: nx.MultiDiGraph, path: list[int], weight: str
) -> dict[str, object]:
    """Düğüm yolundan koordinat + mesafe/süre/risk metriklerini toplar.

    Ardışık düğüm çiftleri için gerçekte seçilen (en düşük ``weight``'li) kenar
    kullanılır. ``risk_exposure = sum(risk * length)``, ``mean_risk`` uzunlukla
    ağırlıklı ortalama risktir.
    """
    coords: list[list[float]] = []
    segments: list[dict] = []
    total_len = 0.0
    total_time = 0.0
    risk_exposure = 0.0
    for u, v in zip(path[:-1], path[1:], strict=True):
        key, data = _min_edge(graph, u, v, weight)
        length = float(data.get("length", 0.0))
        risk = int(data.get("risk_score", 0))
        total_len += length
        total_time += float(data.get("travel_time", 0.0))
        risk_exposure += risk * length
        segments.append(
            {"segment_id": segment_id(u, v, key), "risk_score": risk,
             "length_m": round(length, 1)}
        )

        edge_coords = _edge_coords(graph, u, v, data)
        if coords and edge_coords and coords[-1] == edge_coords[0]:
            edge_coords = edge_coords[1:]  # paylaşılan düğümü tekrarlama
        coords.extend(edge_coords)

    mean_risk = risk_exposure / total_len if total_len > 0 else 0.0
    return {
        "coordinates": coords,
        "distance_m": total_len,
        "time_min": total_time / 60.0,
        "mean_risk": mean_risk,
        "risk_exposure": risk_exposure,
        "segments": segments,
    }


def compute_routes(
    svc: RiskService,
    graph: nx.MultiDiGraph,
    origin: tuple[float, float],
    dest: tuple[float, float],
    t: pd.Timestamp,
    lam: float | None = None,
) -> dict | None:
    """En hızlı ve en güvenli rotayı hesaplar ve karşılaştırmalı özet döner.

    Graf kenarları :func:`annotate_risk` ile ``t`` anındaki risk skoru ve
    ağırlıklarla işlenir (graf YERİNDE değiştirilir). En hızlı rota ``w_fast``
    (yalnızca süre), en güvenli rota ``w_safe`` (``lam`` ile harmanlanmış)
    ağırlığıyla ``networkx.shortest_path`` ile bulunur.

    Args:
        svc: Risk skorlama servisi (``svc.cfg.lambda_risk`` varsayılan ``lam``).
        graph: Yol grafı (``travel_time``, ``length``, ``geometry`` içeren).
        origin: Başlangıç ``(lat, lng)``.
        dest: Varış ``(lat, lng)``.
        t: Risk skorlama zamanı.
        lam: En güvenli rota risk ceza ağırlığı. ``None`` ise
            ``svc.cfg.lambda_risk`` kullanılır. ``0`` ise güvenli = hızlı.

    Returns:
        Rota bulunursa şu yapıdaki sözlük, aksi halde ``None``::

            {
              "fastest": {"coordinates": [[lat,lng],...], "distance_m", "time_min",
                          "mean_risk", "risk_exposure"},
              "safest":  {... aynı alanlar ...},
              "summary": {"fastest_min", "safest_min", "extra_min",
                          "risk_reduction_pct"},
            }

        ``coordinates`` ``[lat, lng]`` sırasındadır (Leaflet için; GeoJSON değil).
        ``risk_reduction_pct = 100 * (fastest.risk_exposure - safest.risk_exposure)
        / fastest.risk_exposure`` (fastest > 0 ise, aksi halde 0).
    """
    import osmnx as ox

    lam_safe = float(svc.cfg.lambda_risk if lam is None else lam)

    annotate_risk(graph, svc, t)
    if lam is not None:
        _set_safe_weight(graph, lam_safe)

    # En yakın düğümler: origin/dest = (lat, lng) → X=lng, Y=lat.
    o_node = ox.distance.nearest_nodes(graph, X=origin[1], Y=origin[0])
    d_node = ox.distance.nearest_nodes(graph, X=dest[1], Y=dest[0])

    try:
        fast_path = nx.shortest_path(graph, o_node, d_node, weight="w_fast")
        safe_path = nx.shortest_path(graph, o_node, d_node, weight="w_safe")
    except nx.NetworkXNoPath:
        logger.error(
            "Rota bulunamadı: origin=%s (düğüm %s) → dest=%s (düğüm %s).",
            origin,
            o_node,
            dest,
            d_node,
        )
        return None

    fastest = _summarize_path(graph, fast_path, "w_fast")
    safest = _summarize_path(graph, safe_path, "w_safe")

    f_exp = float(fastest["risk_exposure"])
    s_exp = float(safest["risk_exposure"])
    risk_reduction_pct = 100.0 * (f_exp - s_exp) / f_exp if f_exp > 0 else 0.0

    summary = {
        "fastest_min": float(fastest["time_min"]),
        "safest_min": float(safest["time_min"]),
        "extra_min": float(safest["time_min"]) - float(fastest["time_min"]),
        "risk_reduction_pct": risk_reduction_pct,
    }
    return {"fastest": fastest, "safest": safest, "summary": summary}


if __name__ == "__main__":
    import pandas as pd

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _svc = RiskService.load()
    _graph = roads.load_graph(_svc.cfg)

    # SF içi bilinen iki nokta: City Hall civarı → Fisherman's Wharf civarı.
    _origin = (37.7749, -122.4194)
    _dest = (37.8083, -122.4156)
    _t = pd.Timestamp("2023-02-15 18:00", tz="UTC")  # kış akşamı (yoğun saat)

    _routes = compute_routes(_svc, _graph, _origin, _dest, _t)
    if _routes is None:
        logger.error("Rota hesaplanamadı.")
    else:
        _s = _routes["summary"]
        logger.info(
            "Özet: en hızlı=%.1f dk | en güvenli=%.1f dk | +%.1f dk | risk azalması=%.1f%%",
            _s["fastest_min"],
            _s["safest_min"],
            _s["extra_min"],
            _s["risk_reduction_pct"],
        )
