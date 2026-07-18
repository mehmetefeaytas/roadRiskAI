"""v4 / F1: toplu teslimat rota planlama (çok duraklı sıralama).

Gün başında bir depo + N teslimat noktası (50-500) verildiğinde, duraklar
risk-maliyet dengesiyle (persona USD maliyeti) sıralanır. Tek rota motoru
(`safe_route`) çok-duraklı planlamayı desteklemediğinden bu katman eklenir.

Yaklaşım (bağımlılıksız — OR-tools YOK):
  1. `annotate_risk` grafı `t` anında BİR kez risklendirir (`w_cost` kenar
     maliyeti; graf yerinde). N leg için tekrar risklendirilmez.
  2. Depo + duraklar en yakın düğüme eşlenir; her benzersiz düğümden TEK
     `single_source_dijkstra` çağrısıyla hem maliyet matrisi hem gerçek yollar
     alınır (N+1 Dijkstra — pairwise (N+1)² değil).
  3. Sıralama: açgözlü en-yakın-komşu (NN) + delta-tabanlı 2-opt iyileştirme.
     Bu bir SEZGİSELDİR — optimal turu GARANTİ ETMEZ (`method: "nn_2opt"`
     beyanıyla dürüstçe etiketlenir).
  4. Sıralı bacaklar `safe_route._summarize_path` ile RouteLeg'lere çevrilir
     (gerçek geometri + USD maliyet dökümü).

DÜRÜSTLÜK: maliyetler `cost_model` persona parametreleriyle hesaplanır; USD
birim fiyatları config'teki açık varsayımlardır (model çıktısı değil). Sıralama
sezgiseldir; büyük N'de 2-opt sweep sınırı loglanır.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import networkx as nx

from roadrisk.routing import cost_model, safe_route

if TYPE_CHECKING:  # pragma: no cover
    import pandas as pd

    from roadrisk.features.crime_index import CrimeIndex
    from roadrisk.models.predict import RiskService

logger = logging.getLogger(__name__)

#: Duraklar için üst sınır (istek doğrulaması API katmanında da uygulanır).
MAX_STOPS = 500
#: 2-opt tam sweep üst sınırı (yakınsama + büyük N'de zaman koruması).
_TWO_OPT_MAX_SWEEPS = 40
INF = float("inf")


def _nn_order(n: int, cost) -> list[int]:  # noqa: ANN001
    """Depodan (indeks 0) başlayan açgözlü en-yakın-komşu ziyaret sırası."""
    unvisited = set(range(1, n))
    order = [0]
    cur = 0
    while unvisited:
        nxt = min(unvisited, key=lambda j: cost(cur, j))
        order.append(nxt)
        unvisited.discard(nxt)
        cur = nxt
    return order


def _two_opt(order: list[int], cost) -> list[int]:  # noqa: ANN001
    """Açık-yol 2-opt: depoyu (order[0]) sabit tutar, delta ile hızlı değerlendirir.

    Sezgisel — yerel optimuma yakınsar, global optimum GARANTİ değildir.
    Sweep sayısı `_TWO_OPT_MAX_SWEEPS` ile sınırlıdır (loglanır).
    """
    n = len(order)
    if n < 4:
        return order

    def seg_cost(a: int, b: int) -> float:
        return cost(order[a], order[b])

    sweeps = 0
    improved = True
    while improved and sweeps < _TWO_OPT_MAX_SWEEPS:
        improved = False
        sweeps += 1
        for i in range(1, n - 1):
            for k in range(i + 1, n):
                # [i..k] ters çevrilirse maliyet değişimi (yalnız uç kenarlar).
                before = seg_cost(i - 1, i)
                after = cost(order[i - 1], order[k])
                if k + 1 < n:
                    before += seg_cost(k, k + 1)
                    after += cost(order[i], order[k + 1])
                if after < before - 1e-9:
                    order[i : k + 1] = order[i : k + 1][::-1]
                    improved = True
    if sweeps >= _TWO_OPT_MAX_SWEEPS:
        logger.info("2-opt sweep sınırına (%d) ulaşıldı — sıralama sezgiseldir.", sweeps)
    return order


def plan_batch(
    svc: RiskService,
    graph: nx.MultiDiGraph,
    depot: tuple[float, float],
    stops: list[tuple[float, float]],
    t: pd.Timestamp,
    persona: cost_model.PersonaParams,
    crime: CrimeIndex | None = None,
    risk_map: dict[str, int] | None = None,
) -> dict | None:
    """Depo + durakları USD maliyet dengesiyle sıralar ve rota bacaklarını döner.

    Returns: sözlük (aşağıdaki yapı) veya rota kurulamıyorsa ``None``::

        {"ordered_stops": [{"order", "stop_index", "lat", "lng"}...],
         "legs": [RouteLeg...],
         "total": {"distance_m","time_min","ops_usd","safety_usd","total_usd"},
         "method": "nn_2opt", "note": "...", "n_dijkstra": int, "elapsed_ms": int}

    ``ordered_stops`` depoyla başlar (``stop_index = -1``); duraklar orijinal
    listedeki 0-tabanlı indeksleriyle ziyaret sırasında döner.
    """
    import osmnx as ox

    if len(stops) > MAX_STOPS:
        raise ValueError(f"En fazla {MAX_STOPS} durak; {len(stops)} verildi.")
    if not stops:
        raise ValueError("En az bir teslimat noktası gerekli.")

    safe_route.annotate_risk(
        graph, svc, t, crime=crime, persona=persona, risk_map=risk_map
    )

    pts = [depot, *stops]  # indeks 0 = depo
    nodes = [
        ox.distance.nearest_nodes(graph, X=lng, Y=lat) for (lat, lng) in pts
    ]

    # Her benzersiz düğümden tek Dijkstra: hem maliyet hem gerçek yol.
    t0 = time.perf_counter()
    dist_map: dict[int, dict] = {}
    path_map: dict[int, dict] = {}
    for nd in set(nodes):
        d, p = nx.single_source_dijkstra(graph, nd, weight="w_cost")
        dist_map[nd] = d
        path_map[nd] = p
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    n = len(pts)

    def cost(i: int, j: int) -> float:
        if nodes[i] == nodes[j]:
            return 0.0
        return dist_map[nodes[i]].get(nodes[j], INF)

    order = _two_opt(_nn_order(n, cost), cost)

    # Ziyaret sırasındaki ardışık noktalar için bacakları kur.
    legs: list[dict] = []
    total = {
        "distance_m": 0.0, "time_min": 0.0,
        "ops_usd": 0.0, "safety_usd": 0.0, "total_usd": 0.0,
    }
    for a, b in zip(order[:-1], order[1:], strict=True):
        na, nb = nodes[a], nodes[b]
        if na == nb:
            continue  # aynı düğüme düşen noktalar (sıfır bacak)
        path = path_map[na].get(nb)
        if path is None or len(path) < 2:
            logger.error("Bacak kurulamadı: nokta %d → %d (ulaşılamaz).", a, b)
            return None
        leg = safe_route._summarize_path(graph, path, "w_cost", persona=persona)
        costs = leg["costs"]
        leg["ops_usd"] = round(costs["time_usd"] + costs["fuel_usd"], 2)
        leg["safety_usd"] = round(costs["crash_usd"] + costs["crime_usd"], 2)
        total["distance_m"] += float(leg["distance_m"])
        total["time_min"] += float(leg["time_min"])
        total["ops_usd"] += leg["ops_usd"]
        total["safety_usd"] += leg["safety_usd"]
        total["total_usd"] += float(costs["total_usd"])
        legs.append(leg)

    ordered_stops = [
        {
            "order": pos,
            "stop_index": idx - 1,  # depo → -1; duraklar orijinal 0-tabanlı indeks
            "lat": pts[idx][0],
            "lng": pts[idx][1],
        }
        for pos, idx in enumerate(order)
    ]
    total = {k: round(v, 2) for k, v in total.items()}
    return {
        "ordered_stops": ordered_stops,
        "legs": legs,
        "total": total,
        "method": "nn_2opt",
        "note": (
            "Sıralama sezgiseldir (en-yakın-komşu + 2-opt); optimal tur garanti "
            "edilmez. Maliyetler persona USD parametreleriyle; birim fiyatlar "
            "config varsayımıdır, risk gerçek modelden."
        ),
        "n_dijkstra": len(set(nodes)),
        "elapsed_ms": elapsed_ms,
    }
