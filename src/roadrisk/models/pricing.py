"""v4 / S1: sigorta poliçe fiyatlama + hasar doğrulama bağlamı.

İki ürün:
  * Yıllık MARUZİYET skoru — bir adres/rotanın segment risklerinin zaman-ağırlıklı
    toplamı. Temsili bir zaman ızgarası (mevsim × gün-tipi × saat) üzerinden gerçek
    modelle (`RiskService.score_timeline`) skorlanır → poliçe primi tabanı.
  * Hasar bağlamı — bildirilen bir yer-zamanın o andaki risk skoru + ağ persentili
    ("bu nokta o saatte 95. persentildeydi") + belirsizlik bandı.

DÜRÜSTLÜK: prim rakamı MODELDEN GELMEZ. Maruziyet skoru gerçek modelden
(kalibre P(kaza)) türetilir; prim = base_rate + risk_load · maruziyet · profil
formülüyle hesaplanır ve base_rate/risk_load config'teki açık AKTÜERYAL
varsayımlardır (bkz. `cost_model` USD deseni). Persentil GERÇEK skor dağılımından.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:  # pragma: no cover
    from roadrisk.config import Config
    from roadrisk.models.predict import RiskService

logger = logging.getLogger(__name__)


def _grid_timestamps(cfg: Config) -> list[pd.Timestamp]:
    """Temsili yıllık ızgara: 4 mevsim × (hafta içi + hafta sonu) × 24 saat.

    Tüm zaman damgaları veri penceresi [date_start, date_end] İÇİNDEDİR (replay
    skorlanabilir). 4×2×24 = 192 temsili nokta. Böylece maruziyet skoru gün/saat
    ve mevsim dağılımını (karanlık/yoğun saat, kış/yaz) dengeli örnekler.
    """
    lo = pd.Timestamp(cfg.date_start, tz="UTC")
    hi = pd.Timestamp(cfg.date_end, tz="UTC")
    span_days = max((hi - lo).days, 1)
    stamps: list[pd.Timestamp] = []
    for q in range(4):
        anchor = lo + pd.Timedelta(days=int(span_days * (q + 0.5) / 4))
        monday = (anchor - pd.Timedelta(days=int(anchor.weekday()))).normalize()
        saturday = monday + pd.Timedelta(days=5)
        for day in (monday, saturday):
            day = min(max(day, lo.normalize()), hi.normalize())
            stamps.extend(day + pd.Timedelta(hours=h) for h in range(24))
    return stamps


def annual_exposure(
    risk_svc: RiskService, segment_ids: list[str], cfg: Config
) -> dict:
    """Segmentlerin zaman-ağırlıklı yıllık risk maruziyetini hesaplar.

    Maruziyet (mesafe-ağırlıklı, `cost_model` deseni): segment başına
    ``(zaman_ağırlıklı_ortalama_risk / 100) · uzunluk_km``. Toplam maruziyet
    poliçe priminin tabanıdır.

    Returns::

        {"segments": [{"segment_id","mean_risk","length_m","exposure_km"}...],
         "total_exposure_km": float, "mean_risk": float,
         "n_timestamps": int, "method": "time_weighted_grid"}
    """
    stamps = _grid_timestamps(cfg)
    lengths = risk_svc.segments.set_index("segment_id")["length_m"]
    per_seg: list[dict] = []
    total_exposure = 0.0
    weighted_risk_sum = 0.0
    total_km = 0.0
    for sid in segment_ids:
        risks = risk_svc.score_timeline(sid, stamps)
        mean_risk = float(np.mean(risks)) if risks else 0.0
        length_m = float(lengths.get(sid, 0.0))
        km = length_m / 1000.0
        exposure = (mean_risk / 100.0) * km
        total_exposure += exposure
        weighted_risk_sum += mean_risk * km
        total_km += km
        per_seg.append({
            "segment_id": sid,
            "mean_risk": round(mean_risk, 1),
            "length_m": round(length_m, 1),
            "exposure_km": round(exposure, 4),
        })
    return {
        "segments": per_seg,
        "total_exposure_km": round(total_exposure, 4),
        "mean_risk": round(weighted_risk_sum / total_km, 1) if total_km > 0 else 0.0,
        "n_timestamps": len(stamps),
        "method": "time_weighted_grid",
    }


def price_policy(total_exposure_km: float, cfg: Config, profile: str = "personal") -> dict:
    """Maruziyet-km → yıllık prim tahmini (config aktüeryal varsayımlarıyla).

    prim = base_rate + risk_load · maruziyet_km · profil_çarpanı.
    Bilinmeyen profil → çarpan 1.0.
    """
    pc = cfg.pricing
    prof = pc.profiles.get(profile)
    mult = prof.load_multiplier if prof is not None else 1.0
    risk_load = pc.risk_load_usd_per_exposure_km * mult * float(total_exposure_km)
    premium = pc.base_rate_usd + risk_load
    return {
        "profile": profile,
        "base_rate_usd": round(pc.base_rate_usd, 2),
        "load_multiplier": mult,
        "risk_load_usd": round(risk_load, 2),
        "premium_usd": round(premium, 2),
        "note": (
            "Prim = taban + risk_yükü·maruziyet·profil. Taban ve risk_yükü config'te "
            "açık AKTÜERYAL varsayımdır (modelden gelmez); maruziyet gerçek modelden."
        ),
    }


def claim_context(
    risk_svc: RiskService, segment_id: str, t: pd.Timestamp
) -> dict:
    """Bir hasar bildiriminin yer-zaman risk bağlamı (hasar inceleme desteği).

    ``t`` anında TÜM ağ skorlanır; bildirilen segmentin skoru + ağ persentil
    sırası ("bu nokta o saatte %X. persentildeydi") + belirsizlik bandı döner.
    Persentil GERÇEK skor dağılımındandır (uydurulmaz).
    """
    scored = risk_svc.score_all(t)
    by_seg = scored.set_index("segment_id")
    if segment_id not in by_seg.index:
        raise KeyError(segment_id)
    seg_score = int(by_seg.at[segment_id, "risk_score"])
    all_scores = scored["risk_score"].to_numpy()
    # Persentil sırası: bu skordan düşük segmentlerin oranı (0-100).
    percentile = float((all_scores < seg_score).mean() * 100.0)
    interval = None
    if risk_svc.bands is not None:
        lo, hi = risk_svc.bands.interval(np.array([seg_score]))
        interval = [int(lo[0]), int(hi[0])]
    return {
        "segment_id": segment_id,
        "t": t.isoformat(),
        "risk_score": seg_score,
        "network_percentile": round(percentile, 1),
        "interval": interval,
        "note": (
            "Risk skoru gerçek modelden (kalibre P(kaza) 0-100); persentil o andaki "
            "ağ skor dağılımının gerçek sırasıdır. Aktüeryal/hukuki karar değildir."
        ),
    }
