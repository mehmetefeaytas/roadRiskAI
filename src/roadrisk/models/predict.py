"""Paylaşımlı skorlama servisi: (segment, zaman) → 0–100 risk skoru.

Feature kurulumu EĞİTİMLE BİREBİR AYNIDIR: `build_table._add_*` fonksiyonları
yeniden kullanılır; böylece serving ile eğitim arasında sürüklenme (drift) olmaz.
API (Faz 6), rota motoru (Faz 7) ve açıklama (Faz 5) bu servisi kullanır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd
from catboost import Pool

from roadrisk.config import Config, get_config
from roadrisk.data import crashes as crashes_mod
from roadrisk.features import build_table, map_match
from roadrisk.models import baseline

if TYPE_CHECKING:
    import geopandas as gpd
    from catboost import CatBoostClassifier

logger = logging.getLogger(__name__)


@dataclass
class RiskService:
    """Eğitilmiş modeli ve gerekli tabloları bellekte tutan skorlama servisi."""

    cfg: Config
    model: CatBoostClassifier
    calibrator: baseline.RiskCalibrator
    features: list[str]
    segments: gpd.GeoDataFrame
    matched: pd.DataFrame

    @classmethod
    def load(cls, cfg: Config | None = None) -> RiskService:
        """Model + kalibratör + segment/kaza tablolarını yükler."""
        cfg = cfg or get_config()
        model, calibrator, meta = baseline.load_trained()
        segments = _load_segments(cfg)
        matched = _load_matched(cfg)
        logger.info(
            "RiskService yüklendi: %d segment, %d eşleşmiş kaza, %d öznitelik",
            len(segments), len(matched), len(meta["features"]),
        )
        return cls(
            cfg=cfg,
            model=model,
            calibrator=calibrator,
            features=meta["features"],
            segments=segments,
            matched=matched,
        )

    def _feature_frame(self, segment_ids: list[str], t: pd.Timestamp) -> pd.DataFrame:
        """Verilen segment/zaman için EĞİTİMLE AYNI özellik çerçevesini kurar."""
        base = pd.DataFrame(
            {"segment_id": segment_ids, "timestamp_utc": pd.Timestamp(t)}
        )
        base["timestamp_utc"] = pd.to_datetime(base["timestamp_utc"], utc=True)
        base = build_table._add_temporal(base, self.cfg)
        base = build_table._add_weather(base, self.cfg)
        base = build_table._add_road(base, self.segments)
        base = build_table._add_historical(base, self.matched)
        base = build_table._add_neighbor_history(base, self.segments, self.matched)
        base = build_table._add_interactions(base)
        return base

    def score(self, segment_ids: list[str], t: pd.Timestamp) -> pd.DataFrame:
        """Segment listesi için t anındaki olasılık + 0–100 risk skoru döner."""
        frame = self._feature_frame(segment_ids, t)
        x = baseline.prepare_x(frame, self.features)
        cat_idx = [i for i, c in enumerate(x.columns) if c in baseline.CAT_FEATURES]
        prob = self.model.predict_proba(Pool(x, cat_features=cat_idx))[:, 1]
        risk = self.calibrator.risk_score(prob)
        out = frame[["segment_id"]].copy()
        out["prob"] = prob
        out["risk_score"] = risk.astype(int)
        return out

    def score_all(self, t: pd.Timestamp) -> pd.DataFrame:
        """Tüm segmentler için t anındaki risk skorunu döner."""
        return self.score(self.segments["segment_id"].tolist(), t)

    def score_timeline(self, segment_id: str, timestamps: list[pd.Timestamp]) -> list[int]:
        """Tek segment için birden çok zaman damgasını TEK geçişte skorlar."""
        base = pd.DataFrame(
            {"segment_id": segment_id, "timestamp_utc": pd.DatetimeIndex(timestamps)}
        )
        base = build_table._add_temporal(base, self.cfg)
        base = build_table._add_weather(base, self.cfg)
        base = build_table._add_road(base, self.segments)
        base = build_table._add_historical(base, self.matched)
        base = build_table._add_neighbor_history(base, self.segments, self.matched)
        base = build_table._add_interactions(base)
        x = baseline.prepare_x(base, self.features)
        cat_idx = [i for i, c in enumerate(x.columns) if c in baseline.CAT_FEATURES]
        prob = self.model.predict_proba(Pool(x, cat_features=cat_idx))[:, 1]
        return [int(v) for v in self.calibrator.risk_score(prob)]

    def feature_row(self, segment_id: str, t: pd.Timestamp) -> pd.DataFrame:
        """Tek (segment, zaman) için model girdisini (tek satır) döner — XAI için."""
        frame = self._feature_frame([segment_id], t)
        return baseline.prepare_x(frame, self.features)

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:
        """t anındaki {segment_id: risk_score} eşlemesi (rota motoru için)."""
        scored = self.score_all(t)
        return dict(zip(scored["segment_id"], scored["risk_score"], strict=True))


def _load_segments(cfg: Config) -> gpd.GeoDataFrame:
    import geopandas as gpd

    path = cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    if not path.exists():
        raise FileNotFoundError(f"Segment tablosu yok: {path}. Önce `make features`.")
    return gpd.read_parquet(path)


def _load_matched(cfg: Config) -> pd.DataFrame:
    path = cfg.paths.resolved("interim") / map_match.MATCHED_CRASHES_PARQUET
    if not path.exists():
        # Eşleşmiş kaza yoksa boş tarihsel bağlam ile devam et.
        logger.warning("Eşleşmiş kaza tablosu yok; tarihsel öznitelikler 0 olacak.")
        return crashes_mod.load_crashes(cfg).iloc[0:0].assign(segment_id="")
    return pd.read_parquet(path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    svc = RiskService.load()
    ts = pd.Timestamp("2023-02-15 18:00", tz="UTC")  # kış akşamı (yoğun saat)
    scored = svc.score_all(ts)
    logger.info("t=%s | segment=%d", ts, len(scored))
    logger.info("risk skoru dağılımı:\n%s", scored["risk_score"].describe().to_string())
    top = scored.nlargest(5, "risk_score")
    logger.info("en riskli 5 segment:\n%s", top.to_string(index=False))
