"""Belediye Top-N önceliklendirme — KSI-ağırlıklı, emerging-risk rozetli.

Sıralama KSI modeli (şiddet-ağırlıklı Tweedie yüzdelik skoru) ile yapılır;
KSI artifact'ı yoksa P(kaza) skoruna dürüstçe geri düşülür (yanıtta hangi
skorun kullanıldığı `ranking` alanıyla beyan edilir).

Emerging-risk rozeti: son 365 günde HİÇ kazası olmayan ama model skoru yüksek
segment — klasik (reaktif) hotspot analizinin göremeyeceği aday. Proaktif
yaklaşımın ürünleşmiş hâli budur.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from roadrisk.models import explain as explain_mod
from roadrisk.product import interventions

if TYPE_CHECKING:
    from roadrisk.models.ksi import KsiService
    from roadrisk.models.predict import RiskService

logger = logging.getLogger(__name__)


def _hist_365d_by_segment(matched: pd.DataFrame, t: pd.Timestamp) -> dict[str, int]:
    """Segment başına t'den önceki son 365 gündeki kaza sayısı."""
    lo = t - pd.Timedelta(days=365)
    m = matched[(matched["crash_dt_utc"] < t) & (matched["crash_dt_utc"] >= lo)]
    return m.groupby("segment_id").size().to_dict()


def top_priorities(
    risk_svc: RiskService,
    ksi_svc: KsiService | None,
    t: pd.Timestamp,
    n: int = 20,
    centroids: dict[str, tuple[float, float]] | None = None,
) -> dict:
    """t anındaki Top-N öncelik listesi (KSI sıralı + açıklama + önlem).

    Returns:
        {"ranking": "ksi"|"crash_prob", "items": [
            {segment_id, ksi_score?, risk_score, interval?, emerging,
             hist_crash_365d, factors, interventions, lat?, lng?}, ...]}
    """
    scored = risk_svc.score_all(t)
    if ksi_svc is not None:
        ksi = ksi_svc.score_all(t)
        merged = ksi.merge(scored, on="segment_id", how="left")
        merged = merged.sort_values("ksi_score", ascending=False)
        ranking = "ksi"
    else:
        merged = scored.sort_values("risk_score", ascending=False)
        ranking = "crash_prob"
        logger.warning("KSI servisi yok; öncelik P(kaza) skoruna göre.")

    hist365 = _hist_365d_by_segment(risk_svc.matched, t)
    # Emerging eşiği: skor dağılımının p90'ı (kullanılan sıralama skoru üzerinden).
    score_col = "ksi_score" if ranking == "ksi" else "risk_score"
    p90 = float(np.percentile(merged[score_col], 90))

    top = merged.head(n)
    explanations = explain_mod.explain_batch(
        risk_svc, [str(s) for s in top["segment_id"]], t, top_k=3
    )

    items: list[dict] = []
    for row in top.itertuples():
        sid = str(row.segment_id)
        h365 = int(hist365.get(sid, 0))
        exp = explanations.get(sid, {})
        factors = exp.get("factors", [])
        item: dict = {
            "segment_id": sid,
            "risk_score": int(row.risk_score),
            "hist_crash_365d": h365,
            "emerging": bool(
                h365 == 0 and float(getattr(row, score_col)) >= p90
            ),
            "factors": factors,
            "interventions": interventions.suggest(factors),
        }
        if ranking == "ksi":
            item["ksi_score"] = int(row.ksi_score)
        if hasattr(row, "risk_lo") and not pd.isna(row.risk_lo):
            item["interval"] = [int(row.risk_lo), int(row.risk_hi)]
        if centroids and sid in centroids:
            item["lat"], item["lng"] = centroids[sid]
        items.append(item)

    return {"ranking": ranking, "t": t.isoformat(), "items": items}
