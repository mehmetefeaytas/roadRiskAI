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
from roadrisk.routing import cost_model

if TYPE_CHECKING:  # pragma: no cover - yalnızca tip denetimi için
    import pandas as pd

    from roadrisk.features.crime_index import CrimeIndex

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


def annotate_risk(
    graph: nx.MultiDiGraph,
    svc: RiskService,
    t: pd.Timestamp,
    crime: CrimeIndex | None = None,
    persona: cost_model.PersonaParams | None = None,
    risk_map: dict[str, int] | None = None,
) -> None:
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
        crime: Suç indeksi servisi; verilirse her kenara ``crime_risk`` işlenir
            (yoksa 0).
        persona: Kargo profili; verilirse her kenara genelleştirilmiş USD
            maliyeti ``w_cost`` işlenir (bkz. `cost_model.edge_cost`).
        risk_map: Önceden hesaplanmış {segment_id: risk} (API saat önbelleği);
            verilmezse ``svc.risk_by_segment(t)`` ile hesaplanır.
    """
    if risk_map is None:
        risk_map = svc.risk_by_segment(t)
    crime_map = crime.risk_by_segment(t) if crime is not None else {}
    lam = float(svc.cfg.lambda_risk)
    missing = 0
    for u, v, key, data in graph.edges(keys=True, data=True):
        sid = segment_id(u, v, key)
        risk = risk_map.get(sid)
        if risk is None:
            missing += 1
            risk = 0
        crime_risk = int(crime_map.get(sid, 0))
        travel_time = float(data.get("travel_time", 0.0))
        data["risk_score"] = int(risk)
        data["crime_risk"] = crime_risk
        data["w_fast"] = travel_time
        data["w_safe"] = _blend_weight(travel_time, risk, lam)
        if persona is not None:
            data["w_cost"] = cost_model.edge_cost(
                travel_time, float(data.get("length", 0.0)), risk, crime_risk, persona
            )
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
    graph: nx.MultiDiGraph,
    path: list[int],
    weight: str,
    persona: cost_model.PersonaParams | None = None,
) -> dict[str, object]:
    """Düğüm yolundan koordinat + mesafe/süre/risk metriklerini toplar.

    Ardışık düğüm çiftleri için gerçekte seçilen (en düşük ``weight``'li) kenar
    kullanılır. ``risk_exposure = sum(risk * length)``, ``mean_risk`` uzunlukla
    ağırlıklı ortalama risktir. `persona` verilirse USD maliyet dökümü
    (``costs``), yakıt litresi (``fuel_l``) ve suç metrikleri de eklenir.
    """
    coords: list[list[float]] = []
    segments: list[dict] = []
    total_len = 0.0
    total_time = 0.0
    risk_exposure = 0.0
    crime_exposure = 0.0
    costs = {"time_usd": 0.0, "fuel_usd": 0.0, "crash_usd": 0.0,
             "crime_usd": 0.0, "total_usd": 0.0}
    for u, v in zip(path[:-1], path[1:], strict=True):
        key, data = _min_edge(graph, u, v, weight)
        length = float(data.get("length", 0.0))
        travel_time = float(data.get("travel_time", 0.0))
        risk = int(data.get("risk_score", 0))
        crime_risk = int(data.get("crime_risk", 0))
        total_len += length
        total_time += travel_time
        risk_exposure += risk * length
        crime_exposure += crime_risk * length
        segments.append(
            {"segment_id": segment_id(u, v, key), "risk_score": risk,
             "crime_risk": crime_risk, "length_m": round(length, 1)}
        )
        if persona is not None:
            bd = cost_model.cost_breakdown(travel_time, length, risk, crime_risk, persona)
            for k in costs:
                costs[k] += bd[k]

        edge_coords = _edge_coords(graph, u, v, data)
        if coords and edge_coords and coords[-1] == edge_coords[0]:
            edge_coords = edge_coords[1:]  # paylaşılan düğümü tekrarlama
        coords.extend(edge_coords)

    mean_risk = risk_exposure / total_len if total_len > 0 else 0.0
    mean_crime = crime_exposure / total_len if total_len > 0 else 0.0
    out: dict[str, object] = {
        "coordinates": coords,
        "distance_m": total_len,
        "time_min": total_time / 60.0,
        "mean_risk": mean_risk,
        "risk_exposure": risk_exposure,
        "mean_crime_risk": mean_crime,
        "crime_exposure": crime_exposure,
        "segments": segments,
    }
    if persona is not None:
        out["fuel_l"] = (total_len / 1000.0) * (persona.fuel_l_per_100km / 100.0)
        out["costs"] = {k: round(v, 2) for k, v in costs.items()}
    return out


def compute_routes(
    svc: RiskService,
    graph: nx.MultiDiGraph,
    origin: tuple[float, float],
    dest: tuple[float, float],
    t: pd.Timestamp,
    lam: float | None = None,
    crime: CrimeIndex | None = None,
    persona: cost_model.PersonaParams | None = None,
    risk_map: dict[str, int] | None = None,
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
        crime: Suç indeksi servisi; verilirse kenar/segment suç riskleri dolar.
        persona: Kargo profili; verilirse ek olarak genelleştirilmiş USD
            maliyetini minimize eden ``recommended`` rota ve ``summary`` içine
            ``cost_comparison`` (en hızlı vs önerilen $ kıyası) eklenir.
            Verilmezse dönüş v0.2 ile aynı şekildedir (geri uyumlu).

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

    annotate_risk(graph, svc, t, crime=crime, persona=persona, risk_map=risk_map)
    if lam is not None:
        _set_safe_weight(graph, lam_safe)

    # En yakın düğümler: origin/dest = (lat, lng) → X=lng, Y=lat.
    o_node = ox.distance.nearest_nodes(graph, X=origin[1], Y=origin[0])
    d_node = ox.distance.nearest_nodes(graph, X=dest[1], Y=dest[0])

    try:
        fast_path = nx.shortest_path(graph, o_node, d_node, weight="w_fast")
        safe_path = nx.shortest_path(graph, o_node, d_node, weight="w_safe")
        rec_path = (
            nx.shortest_path(graph, o_node, d_node, weight="w_cost")
            if persona is not None
            else None
        )
    except nx.NetworkXNoPath:
        logger.error(
            "Rota bulunamadı: origin=%s (düğüm %s) → dest=%s (düğüm %s).",
            origin,
            o_node,
            dest,
            d_node,
        )
        return None

    fastest = _summarize_path(graph, fast_path, "w_fast", persona=persona)
    safest = _summarize_path(graph, safe_path, "w_safe", persona=persona)

    f_exp = float(fastest["risk_exposure"])
    s_exp = float(safest["risk_exposure"])
    risk_reduction_pct = 100.0 * (f_exp - s_exp) / f_exp if f_exp > 0 else 0.0

    summary = {
        "fastest_min": float(fastest["time_min"]),
        "safest_min": float(safest["time_min"]),
        "extra_min": float(safest["time_min"]) - float(fastest["time_min"]),
        "risk_reduction_pct": risk_reduction_pct,
    }
    result = {"fastest": fastest, "safest": safest, "summary": summary}

    if persona is not None and rec_path is not None:
        recommended = _summarize_path(graph, rec_path, "w_cost", persona=persona)
        f_cost = float(fastest["costs"]["total_usd"])  # type: ignore[index]
        r_cost = float(recommended["costs"]["total_usd"])  # type: ignore[index]
        f_crime = float(fastest["crime_exposure"])
        r_crime = float(recommended["crime_exposure"])
        f_crash = float(fastest["risk_exposure"])
        r_crash = float(recommended["risk_exposure"])
        summary["cost_comparison"] = {
            "persona": persona.name,
            "fastest_total_usd": round(f_cost, 2),
            "recommended_total_usd": round(r_cost, 2),
            "extra_cost_usd": round(r_cost - f_cost, 2),
            "extra_min": round(
                float(recommended["time_min"]) - float(fastest["time_min"]), 1
            ),
            "crash_reduction_pct": (
                round(100.0 * (f_crash - r_crash) / f_crash, 1) if f_crash > 0 else 0.0
            ),
            "crime_reduction_pct": (
                round(100.0 * (f_crime - r_crime) / f_crime, 1) if f_crime > 0 else 0.0
            ),
        }
        result["recommended"] = recommended
    return result


#: Pareto taraması ağırlıkları: cost_α = operasyon($) + α · güvenlik($).
PARETO_ALPHAS = (0.25, 0.5, 1.0, 2.0, 4.0)


def pareto_routes(
    svc: RiskService,
    graph: nx.MultiDiGraph,
    origin: tuple[float, float],
    dest: tuple[float, float],
    t: pd.Timestamp,
    persona: cost_model.PersonaParams,
    crime: CrimeIndex | None = None,
    risk_map: dict[str, int] | None = None,
    alphas: tuple[float, ...] = PARETO_ALPHAS,
) -> dict | None:
    """İki-amaçlı Pareto cephesi: operasyon maliyeti vs güvenlik maliyeti.

    Amaçlar (USD, persona parametreleriyle):
      * ``ops_usd``    = zaman + yakıt
      * ``safety_usd`` = λ·kaza + μ·suç maruziyeti

    Her α için ``w = ops + α·safety`` ağırlıklı Dijkstra koşulur (ağırlıklı-toplam
    taraması); tekil yollar toplanır, DOMİNE edilenler elenir (başka bir yol her
    iki eksende de daha iyi/eşit ve birinde kesin iyi ise). ``recommended_index``
    α=1 yolunun (persona'nın kendi dengesi) cephedeki konumudur.

    Not: Ağırlıklı-toplam taraması cephenin yalnız DIŞBÜKEY kısmını bulur —
    bu bilinçli bir yaklaşımdır (tam cephe hesabı demo bütçesi dışı) ve API
    yanıtında `method: "weighted_sum_scan"` ile beyan edilir.
    """
    import osmnx as ox

    annotate_risk(graph, svc, t, crime=crime, persona=persona, risk_map=risk_map)
    # Kenar başına iki bileşen bir kez hesaplanır; α taraması yalnız ağırlık atar.
    for _u, _v, data in graph.edges(data=True):
        bd = cost_model.cost_breakdown(
            float(data.get("travel_time", 0.0)), float(data.get("length", 0.0)),
            data.get("risk_score", 0), data.get("crime_risk", 0), persona,
        )
        data["_ops"] = bd["time_usd"] + bd["fuel_usd"]
        data["_safety"] = bd["crash_usd"] + bd["crime_usd"]

    o_node = ox.distance.nearest_nodes(graph, X=origin[1], Y=origin[0])
    d_node = ox.distance.nearest_nodes(graph, X=dest[1], Y=dest[0])

    paths: dict[tuple, float] = {}
    for alpha in alphas:
        for _u, _v, data in graph.edges(data=True):
            data["_w"] = max(data["_ops"] + alpha * data["_safety"], cost_model.MIN_EDGE_COST)
        try:
            path = tuple(nx.shortest_path(graph, o_node, d_node, weight="_w"))
        except nx.NetworkXNoPath:
            return None
        if path not in paths:
            paths[path] = alpha  # bu yolu üreten İLK (en operasyon-yanlı) α

    alts = []
    for path, alpha in paths.items():
        leg = _summarize_path(graph, list(path), "_w", persona=persona)
        costs = leg["costs"]
        leg["alpha"] = alpha
        leg["ops_usd"] = round(costs["time_usd"] + costs["fuel_usd"], 2)
        leg["safety_usd"] = round(costs["crash_usd"] + costs["crime_usd"], 2)
        alts.append(leg)

    # Domine eleme: (ops, safety) ikilisinde kesin kötüleri at.
    non_dom = [
        a for a in alts
        if not any(
            (b["ops_usd"] <= a["ops_usd"] and b["safety_usd"] <= a["safety_usd"]
             and (b["ops_usd"] < a["ops_usd"] or b["safety_usd"] < a["safety_usd"]))
            for b in alts if b is not a
        )
    ]
    non_dom.sort(key=lambda a: a["ops_usd"])
    # Önerilen: α=1'e en yakın α ile üretilmiş alternatif.
    rec = min(range(len(non_dom)), key=lambda i: abs(non_dom[i]["alpha"] - 1.0))
    return {
        "alternatives": non_dom,
        "recommended_index": rec,
        "method": "weighted_sum_scan",
        "alphas": list(alphas),
    }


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
