"""Paylaşımlı skorlama servisi: (segment, zaman) → 0–100 risk skoru.

Feature kurulumu EĞİTİMLE BİREBİR AYNIDIR: `build_table._add_*` fonksiyonları
yeniden kullanılır; böylece serving ile eğitim arasında sürüklenme (drift) olmaz.
API (Faz 6), rota motoru (Faz 7) ve açıklama (Faz 5) bu servisi kullanır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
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
    poi: pd.DataFrame | None = None
    exposure: pd.DataFrame | None = None
    bands: object | None = None  # UncertaintyBands | None
    adj: tuple | None = None     # (csr_matrix, idx) — komşu matvec önbelleği

    @classmethod
    def load(
        cls, cfg: Config | None = None, models_dir: Path | None = None
    ) -> RiskService:
        """Model + kalibratör + segment/kaza/POI/exposure tablolarını yükler.

        `models_dir`: bölge-başına artifact dizini (çoklu-bölge API);
        verilmezse `baseline.MODELS_DIR` (geri uyumlu).
        """
        from roadrisk.data.exposure import load_exposure
        from roadrisk.features.poi import load_poi
        from roadrisk.models.uncertainty import UncertaintyBands

        cfg = cfg or get_config()
        model, calibrator, meta = baseline.load_trained(models_dir)
        segments = _load_segments(cfg)
        matched = _load_matched(cfg)
        # POI/exposure: yalnız model bunları kullanıyorsa yükle (eski
        # artifact'la geriye uyumluluk — parite meta['features'] üzerinden).
        feats = set(meta["features"])
        poi = load_poi(cfg) if "dist_school_m" in feats else None
        exposure = load_exposure(cfg) if "est_hourly_volume" in feats else None
        unc_path = (models_dir or baseline.MODELS_DIR) / baseline.UNCERTAINTY_FILE
        bands = UncertaintyBands.from_json(unc_path) if unc_path.exists() else None
        # Komşuluk CSR'ı bir kez kurulur (her score_all çağrısında değil).
        from roadrisk.features.adjacency import adjacency_csr

        adj = adjacency_csr(segments)
        logger.info(
            "RiskService yüklendi: %d segment, %d eşleşmiş kaza, %d öznitelik, "
            "POI=%s, exposure=%s, belirsizlik=%s",
            len(segments), len(matched), len(meta["features"]),
            poi is not None, exposure is not None, bands is not None,
        )
        return cls(
            cfg=cfg,
            model=model,
            calibrator=calibrator,
            features=meta["features"],
            segments=segments,
            matched=matched,
            poi=poi,
            exposure=exposure,
            bands=bands,
            adj=adj,
        )

    def _feature_frame(
        self,
        segment_ids: list[str],
        t: pd.Timestamp,
        overrides: dict[str, dict] | None = None,
    ) -> pd.DataFrame:
        """Verilen segment/zaman için EĞİTİMLE AYNI özellik çerçevesini kurar.

        `overrides`: what-if karşı-olgu için `{segment_id: {maxspeed_kph|highway|
        lanes: değer}}`. Verilirse yalnız YOL özniteliği (`_add_road`) değiştirilmiş
        bir segments KOPYASI kullanılır; parquet'e dokunulmaz. Komşu-kaza propagasyonu
        (`_add_neighbor_history`) ve tarihsel sayımlar override'dan ETKİLENMEZ — çünkü
        bunlar kaza geçmişine bağlıdır, yol tasarımına değil (dürüst davranış).
        """
        base = pd.DataFrame(
            {"segment_id": segment_ids, "timestamp_utc": pd.Timestamp(t)}
        )
        base["timestamp_utc"] = pd.to_datetime(base["timestamp_utc"], utc=True)
        base = build_table._add_temporal(base, self.cfg)
        base = build_table._add_weather(
            base, self.cfg, wx=self._wx(pd.DatetimeIndex(base["timestamp_utc"]))
        )
        seg_source = (
            _apply_overrides(self.segments, overrides) if overrides else self.segments
        )
        base = build_table._add_road(base, seg_source)
        base = build_table._add_historical(base, self.matched)
        base = build_table._add_neighbor_history(base, self.segments, self.matched, adj=self.adj)
        base = build_table._add_interactions(base)
        base = self._add_context(base)
        return base

    def _wx(self, timestamps: pd.DatetimeIndex) -> pd.DataFrame | None:
        """Skorlama zamanlarına uygun hava çerçevesi (arşiv + gerekirse forecast).

        Zaman damgalarından biri arşiv penceresinin dışındaysa (gelecek), 48s
        forecast çerçevesi arşive eklenir. Forecast alınamazsa yalnız arşivle
        devam edilir ve uyarı loglanır (eksik saat NaN kalır — uydurulmaz).
        """
        from roadrisk.data import weather as weather_mod

        archive_end = pd.Timestamp(self.cfg.date_end, tz="UTC") + pd.Timedelta(hours=23)
        if timestamps.max() <= archive_end:
            return None  # _add_weather varsayılan arşiv yolunu kullanır
        wx = weather_mod.fetch_weather(self.cfg)
        try:
            fc = weather_mod.fetch_forecast(self.cfg)
            wx = pd.concat([wx, fc], ignore_index=True)
        except Exception:  # noqa: BLE001 - ağ hatasında dürüstçe arşivde kal
            logger.exception("Forecast alınamadı; yalnız arşiv hava kullanılacak.")
        return wx

    def _add_context(self, base: pd.DataFrame) -> pd.DataFrame:
        """POI + exposure özniteliklerini (varsa) ekler — eğitimle parite."""
        from roadrisk.data.exposure import _add_exposure
        from roadrisk.features.poi import _add_poi

        if self.poi is not None:
            base = _add_poi(base, self.poi)
        if self.exposure is not None:
            base = _add_exposure(base, self.exposure)
        return base

    def score(
        self,
        segment_ids: list[str],
        t: pd.Timestamp,
        overrides: dict[str, dict] | None = None,
    ) -> pd.DataFrame:
        """Segment listesi için t anındaki olasılık + 0–100 risk skoru döner.

        Belirsizlik bantları mevcutsa `risk_lo`/`risk_hi` kolonları da eklenir.
        `overrides` verilirse karşı-olgu (what-if) skorlaması yapılır — bkz.
        `_feature_frame`.
        """
        frame = self._feature_frame(segment_ids, t, overrides)
        x = baseline.prepare_x(frame, self.features)
        cat_idx = [i for i, c in enumerate(x.columns) if c in baseline.CAT_FEATURES]
        prob = self.model.predict_proba(Pool(x, cat_features=cat_idx))[:, 1]
        risk = self.calibrator.risk_score(prob)
        out = frame[["segment_id"]].copy()
        out["prob"] = prob
        out["risk_score"] = risk.astype(int)
        if self.bands is not None:
            lo, hi = self.bands.interval(risk)
            out["risk_lo"] = lo
            out["risk_hi"] = hi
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
        base = build_table._add_weather(
            base, self.cfg, wx=self._wx(pd.DatetimeIndex(base["timestamp_utc"]))
        )
        base = build_table._add_road(base, self.segments)
        base = build_table._add_historical(base, self.matched)
        base = build_table._add_neighbor_history(base, self.segments, self.matched, adj=self.adj)
        base = build_table._add_interactions(base)
        base = self._add_context(base)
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


_OVERRIDABLE = ("maxspeed_kph", "highway", "lanes")


def _apply_overrides(
    segments: gpd.GeoDataFrame, overrides: dict[str, dict]
) -> gpd.GeoDataFrame:
    """Yol özniteliklerini (maxspeed_kph/highway/lanes) geçici değiştirilmiş KOPYA.

    What-if karşı-olgu için: parquet'e dokunulmaz, yalnız bellekte kopya üzerinde
    değişiklik yapılır. Yalnız `_OVERRIDABLE` alanları uygulanır; bilinmeyen
    segment_id sessizce atlanır (istek doğrulaması API katmanında).
    """
    seg = segments.copy()
    id_col = seg["segment_id"]
    for sid, changes in overrides.items():
        mask = (id_col == sid).to_numpy()
        if not mask.any():
            continue
        for col, val in changes.items():
            if col in _OVERRIDABLE and val is not None:
                seg.loc[mask, col] = val
    return seg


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
