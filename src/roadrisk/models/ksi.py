"""KSI-ağırlıklı şiddet modeli — belediye önceliklendirmesi için.

Hedef: `ksi_weighted` = kazaların şiddet-ağırlıklı toplamı
(fatal=10, injury=5, pdo=1; `config.severity_weights`). Ölümlü/ciddi kazayı
maddi-hasarlıdan çok daha ağır sayan Vision Zero mantığı.

Model: CatBoost **Tweedie regresörü** (sıfır-şişkin, sağa çarpık hedefe uygun).
Skor: ham tahminin eğitim dağılımı içindeki YÜZDELİK SIRASI (0-100) — kalibre
olasılık DEĞİLDİR ve API/UI'da "KSI öncelik skoru (göreli)" diye etiketlenir.
Harita/rota, kalibre P(kaza) modelinde kalır; priority + backtest bunu kullanır.
"""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool
from scipy.stats import spearmanr

from roadrisk.config import Config, get_config
from roadrisk.models import baseline

logger = logging.getLogger(__name__)

KSI_MODEL_FILE = "catboost_ksi.cbm"
KSI_META_FILE = "ksi_meta.json"
TARGET = "ksi_weighted"


def _make_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    return baseline.prepare_x(df), df[TARGET].astype(float)


def train_ksi(cfg: Config | None = None) -> dict:
    """KSI modelini eğitir, zamansal holdout ile değerlendirir ve kaydeder.

    Metrikler (dürüst): Spearman sıra korelasyonu (skorun sıralama gücü),
    PR-AUC (ksi>0 ikili indirgeme ile) ve KSI-yakalama@top%10 (test KSI
    kütlesinin, skorca ilk %10 satırda yakalanan payı).
    """
    cfg = cfg or get_config()
    df = baseline.load_table(cfg)
    if TARGET not in df.columns:
        raise ValueError(
            f"Tabloda {TARGET!r} yok — önce `make features` (WP4 sonrası tablo)."
        )

    train, test = baseline.temporal_split(df, cfg)
    x_tr, y_tr = _make_xy(train)
    x_te, y_te = _make_xy(test)
    cat_idx = [i for i, c in enumerate(x_tr.columns) if c in baseline.CAT_FEATURES]

    model = CatBoostRegressor(
        loss_function="Tweedie:variance_power=1.5",
        iterations=cfg.model.iterations,
        depth=cfg.model.depth,
        learning_rate=cfg.model.learning_rate,
        random_seed=cfg.random_seed,
        verbose=False,
    )
    model.fit(Pool(x_tr, y_tr, cat_features=cat_idx))
    pred_te = model.predict(Pool(x_te, cat_features=cat_idx))

    rho = float(spearmanr(y_te, pred_te).statistic)
    from sklearn.metrics import average_precision_score

    y_bin = (y_te > 0).astype(int)
    pr_auc = float(average_precision_score(y_bin, pred_te))
    # KSI-yakalama@top%10: skorca ilk %10 satır, test KSI kütlesinin ne kadarını içerir?
    k = max(1, len(pred_te) // 10)
    top_idx = np.argsort(-pred_te)[:k]
    ksi_capture = float(y_te.to_numpy()[top_idx].sum() / max(y_te.sum(), 1e-9))

    metrics = {
        "spearman": rho,
        "pr_auc_ksi_pos": pr_auc,
        "base_rate_ksi_pos": float(y_bin.mean()),
        "ksi_capture_top10pct": ksi_capture,
        "n_train": len(train), "n_test": len(test),
    }
    logger.info("KSI holdout: Spearman=%.3f, PR-AUC(ksi>0)=%.4f, yakalama@%%10=%.3f",
                rho, pr_auc, ksi_capture)

    # Final model tüm veriyle; yüzdelik eşlemesi final tahmin dağılımından.
    x_all, y_all = _make_xy(df)
    final = CatBoostRegressor(
        loss_function="Tweedie:variance_power=1.5",
        iterations=cfg.model.iterations,
        depth=cfg.model.depth,
        learning_rate=cfg.model.learning_rate,
        random_seed=cfg.random_seed,
        verbose=False,
    )
    final.fit(Pool(x_all, y_all, cat_features=cat_idx))
    pred_all = final.predict(Pool(x_all, cat_features=cat_idx))
    # Yüzdelik referansı: sıralı tahminler (servingde searchsorted ile 0-100).
    ref = np.sort(pred_all)

    baseline.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    final.save_model(str(baseline.MODELS_DIR / KSI_MODEL_FILE))
    (baseline.MODELS_DIR / KSI_META_FILE).write_text(
        json.dumps(
            {
                "features": list(x_all.columns),
                "cat_features": baseline.CAT_FEATURES,
                "target": TARGET,
                "metrics": metrics,
                "percentile_ref": ref[:: max(1, len(ref) // 2000)].tolist(),
                "note": (
                    "Skor = tahminin eğitim dağılımındaki yüzdelik sırası (0-100), "
                    "göreli KSI önceliği; kalibre olasılık değildir."
                ),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("KSI modeli kaydedildi: %s", baseline.MODELS_DIR / KSI_MODEL_FILE)
    return metrics


class KsiService:
    """(segment, t) → 0-100 göreli KSI öncelik skoru (yüzdelik)."""

    def __init__(self, model: CatBoostRegressor, ref: np.ndarray, features: list[str],
                 risk_svc) -> None:  # noqa: ANN001 - RiskService (döngüsel import önlenir)
        self._model = model
        self._ref = ref
        self._features = features
        self._risk_svc = risk_svc

    @classmethod
    def load(cls, risk_svc, cfg: Config | None = None, models_dir=None):  # noqa: ANN001, ANN206
        """Kaydedilmiş KSI modelini yükler; artifact yoksa None döner."""
        d = models_dir or baseline.MODELS_DIR
        path = d / KSI_MODEL_FILE
        meta_path = d / KSI_META_FILE
        if not path.exists() or not meta_path.exists():
            logger.warning("KSI artifact yok (%s); KSI servisi kapalı.", path)
            return None
        model = CatBoostRegressor()
        model.load_model(str(path))
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return cls(
            model=model,
            ref=np.asarray(meta["percentile_ref"], dtype=float),
            features=meta["features"],
            risk_svc=risk_svc,
        )

    def score(
        self,
        segment_ids: list[str],
        t: pd.Timestamp,
        overrides: dict[str, dict] | None = None,
    ) -> pd.DataFrame:
        """Segment listesi için t anındaki KSI yüzdelik skoru.

        `overrides` verilirse karşı-olgu (what-if) skorlaması yapılır —
        RiskService ile aynı özellik-çerçevesi override yolunu paylaşır.
        Çıktı GÖRELİ yüzdelik (0-100); mutlak KSI/olay sayısı DEĞİL.
        """
        svc = self._risk_svc
        frame = svc._feature_frame(segment_ids, t, overrides)
        x = baseline.prepare_x(frame, self._features)
        cat_idx = [i for i, c in enumerate(x.columns) if c in baseline.CAT_FEATURES]
        pred = self._model.predict(Pool(x, cat_features=cat_idx))
        pct = 100.0 * np.searchsorted(self._ref, pred, side="right") / len(self._ref)
        out = frame[["segment_id"]].copy()
        out["ksi_score"] = np.clip(np.round(pct), 0, 100).astype(int)
        return out

    def score_all(self, t: pd.Timestamp) -> pd.DataFrame:
        """Tüm segmentler için t anındaki KSI yüzdelik skoru."""
        return self.score(self._risk_svc.segments["segment_id"].tolist(), t)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    train_ksi()
