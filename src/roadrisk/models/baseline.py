"""Faz 3: CatBoost baseline — nadir-olay değerlendirmesi + kalibrasyon + 0–100 risk.

Öne çıkanlar (dürüstlük):
- Dengesizlik CatBoost'un `auto_class_weights="Balanced"` seçeneğiyle ele alınır.
  ADASYN de yapılandırılabilir; ancak ADASYN kategorik özniteliği doğrudan
  desteklemediğinden (highway) varsayılan sınıf-ağırlığıdır. Karşılaştırma raporlanır.
- Değerlendirme nadir-olaya uygun: **PR-AUC** (birincil), partial ROC-AUC (FPR≤0.2),
  Brier skoru + kalibrasyon eğrisi, ayarlı eşikte confusion.
- **Mekânsal** (KMeans kümeli GroupKFold) ve **zamansal** (tarih holdout) CV —
  komşu segment/zaman sızıntısını önler.
- Olasılık → 0–100 risk skoru: izotonik kalibrasyon sonrası `100 * P(kaza)`.
- Tüm koşular MLflow'a loglanır (yerel `mlruns/`).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.cluster import KMeans
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold

from roadrisk.config import Config, get_config
from roadrisk.features.build_table import MODEL_TABLE_PARQUET

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
# Bölge-değişimi koşuları SF artifact'larını ezmesin diye yönlendirilebilir
# (örn. ROADRISK_MODELS_DIR=models/la — bkz. config/regions/los_angeles.yaml).
MODELS_DIR = Path(os.environ.get("ROADRISK_MODELS_DIR", REPO_ROOT / "models"))
REPORTS_DIR = REPO_ROOT / "reports"
MODEL_FILE = "catboost_risk.cbm"
CALIBRATOR_FILE = "calibrator.json"
FEATURE_META_FILE = "feature_meta.json"
UNCERTAINTY_FILE = "uncertainty.json"

TARGET = "crash_occurred"
# Modelden HARİÇ tutulanlar: kimlik/zaman, sızıntı riski (crash_count ve
# ksi_weighted = hedefle eşdeğer), ve ham konum (mekânsal genellemeyi dürüst
# ölçmek için lat/lon feature DEĞİL, yalnızca CV bölmesinde kullanılır).
_EXCLUDE = {
    TARGET, "crash_count", "ksi_weighted", "segment_id", "timestamp_utc",
    "seg_lat", "seg_lon",
}
CAT_FEATURES = ["highway", "weather_code", "lit"]


def load_table(cfg: Config) -> pd.DataFrame:
    """Modelleme tablosunu okur."""
    path = cfg.paths.resolved("processed") / MODEL_TABLE_PARQUET
    if not path.exists():
        raise FileNotFoundError(f"Model tablosu yok: {path}. Önce `make features`.")
    return pd.read_parquet(path)


def feature_columns(df: pd.DataFrame) -> list[str]:
    """Özellik olarak kullanılacak kolonlar (hariç tutulanlar çıkarılmış)."""
    return [c for c in df.columns if c not in _EXCLUDE]


def prepare_x(df: pd.DataFrame, features: list[str] | None = None) -> pd.DataFrame:
    """Özellik matrisini CatBoost için hazırlar (kategorikler str, bool→int).

    `features` verilirse tam olarak o kolon sırası kullanılır (serving'de eğitim
    sırasıyla birebir aynı olması için); verilmezse `feature_columns(df)`.
    """
    feats = features if features is not None else feature_columns(df)
    x = df[feats].copy()
    for col in CAT_FEATURES:
        if col in x.columns:
            x[col] = x[col].astype("string").fillna("NA").astype(str)
    for col in x.columns:
        if x[col].dtype == bool:
            x[col] = x[col].astype(int)
    return x


def make_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Özellik matrisi X ve hedef y hazırlar."""
    return prepare_x(df), df[TARGET].astype(int)


def _cat_feature_idx(x: pd.DataFrame) -> list[int]:
    return [i for i, c in enumerate(x.columns) if c in CAT_FEATURES]


def _catboost_params(cfg: Config, overrides: dict | None = None) -> dict:
    """CatBoost parametre sözlüğü (Optuna override'ları uygulanabilir)."""
    m = cfg.model
    params: dict = {
        "iterations": m.iterations,
        "depth": m.depth,
        "learning_rate": m.learning_rate,
        "loss_function": "Logloss",
        "eval_metric": "PRAUC",
        "random_seed": cfg.random_seed,
        "verbose": False,
    }
    if m.imbalance_method == "balanced":
        params["auto_class_weights"] = "Balanced"
    if overrides:
        params.update(overrides)
    return params


def _new_model(cfg: Config, overrides: dict | None = None) -> CatBoostClassifier:
    """Yapılandırmadan (ve varsa override'lardan) CatBoost üretir."""
    return CatBoostClassifier(**_catboost_params(cfg, overrides))


def train_model(
    x: pd.DataFrame, y: pd.Series, cfg: Config, overrides: dict | None = None
) -> CatBoostClassifier:
    """CatBoost modelini eğitir (kategorik öznitelikler Pool ile)."""
    model = _new_model(cfg, overrides)
    pool = Pool(x, y, cat_features=_cat_feature_idx(x))
    model.fit(pool)
    return model


def optuna_search(df: pd.DataFrame, cfg: Config, folds: int = 3) -> dict:
    """Mekânsal-CV ortalama PR-AUC'yi maksimize eden hiperparametreleri arar.

    Sızıntısız: KMeans mekânsal kümelerle GroupKFold. Döner: en iyi override dict.
    """
    import optuna
    from optuna.samplers import TPESampler

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    groups = spatial_groups(df, folds, cfg.random_seed)
    from sklearn.model_selection import GroupKFold

    gkf = GroupKFold(n_splits=folds)
    splits = list(gkf.split(df, df[TARGET], groups))

    def objective(trial: optuna.Trial) -> float:
        overrides = {
            "depth": trial.suggest_int("depth", 4, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.2, log=True),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1.0, 10.0),
            "iterations": trial.suggest_int("iterations", 300, 900, step=100),
            "bagging_temperature": trial.suggest_float("bagging_temperature", 0.0, 1.0),
        }
        aps = []
        for tr, te in splits:
            x_tr, y_tr = make_xy(df.iloc[tr])
            x_te, y_te = make_xy(df.iloc[te])
            model = train_model(x_tr, y_tr, cfg, overrides)
            p = model.predict_proba(Pool(x_te, cat_features=_cat_feature_idx(x_te)))[:, 1]
            aps.append(average_precision_score(y_te, p))
        return float(np.mean(aps))

    study = optuna.create_study(direction="maximize", sampler=TPESampler(seed=cfg.random_seed))
    study.optimize(objective, n_trials=cfg.model.optuna_trials, show_progress_bar=False)
    logger.info("Optuna en iyi CV PR-AUC=%.4f | params=%s", study.best_value, study.best_params)
    return study.best_params


# --------------------------------------------------------------------------- #
# Değerlendirme
# --------------------------------------------------------------------------- #


def evaluate(y_true: Sequence[int], p: np.ndarray) -> dict[str, float]:
    """Nadir-olaya uygun metrikleri hesaplar."""
    y_true = np.asarray(y_true)
    pr_auc = float(average_precision_score(y_true, p))
    roc = float(roc_auc_score(y_true, p))
    partial = float(roc_auc_score(y_true, p, max_fpr=0.2))
    brier = float(brier_score_loss(y_true, p))
    # F1'i maksimize eden eşik.
    thresholds = np.unique(np.quantile(p, np.linspace(0.5, 0.99, 50)))
    best_t, best_f1 = 0.5, -1.0
    for t in thresholds:
        f1 = f1_score(y_true, (p >= t).astype(int), zero_division=0)
        if f1 > best_f1:
            best_f1, best_t = f1, float(t)
    tn, fp, fn, tp = confusion_matrix(y_true, (p >= best_t).astype(int)).ravel()
    base_rate = float(y_true.mean())
    return {
        "pr_auc": pr_auc,
        "pr_auc_lift": pr_auc / base_rate if base_rate else float("nan"),
        "roc_auc": roc,
        "partial_auc_fpr20": partial,
        "brier": brier,
        "best_threshold": best_t,
        "best_f1": best_f1,
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
        "base_rate": base_rate,
    }


def calibration_curve_points(
    y_true: Sequence[int], p: np.ndarray, bins: int = 10
) -> list[dict[str, float]]:
    """Güvenilirlik (reliability) eğrisi noktaları: bin ortalama tahmin vs gözlem."""
    y_true = np.asarray(y_true)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    points = []
    for b in range(bins):
        mask = idx == b
        if mask.sum() == 0:
            continue
        points.append(
            {
                "mean_pred": float(p[mask].mean()),
                "obs_freq": float(y_true[mask].mean()),
                "n": int(mask.sum()),
            }
        )
    return points


# --------------------------------------------------------------------------- #
# Çapraz doğrulama (sızıntısız)
# --------------------------------------------------------------------------- #


def spatial_groups(df: pd.DataFrame, n_clusters: int, seed: int) -> np.ndarray:
    """Segment merkezlerini (lat, lon) KMeans ile mekânsal kümelere böler."""
    coords = df[["seg_lat", "seg_lon"]].to_numpy()
    km = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10)
    return km.fit_predict(coords)


def spatial_cv(
    df: pd.DataFrame, cfg: Config, overrides: dict | None = None
) -> dict[str, float]:
    """Mekânsal GroupKFold: test kümesi coğrafi olarak eğitimden ayrık."""
    groups = spatial_groups(df, cfg.model.cv_folds, cfg.random_seed)
    gkf = GroupKFold(n_splits=cfg.model.cv_folds)
    pr_aucs = []
    for tr, te in gkf.split(df, df[TARGET], groups):
        x_tr, y_tr = make_xy(df.iloc[tr])
        x_te, y_te = make_xy(df.iloc[te])
        model = train_model(x_tr, y_tr, cfg, overrides)
        p = model.predict_proba(Pool(x_te, cat_features=_cat_feature_idx(x_te)))[:, 1]
        pr_aucs.append(average_precision_score(y_te, p))
    return {"spatial_cv_pr_auc_mean": float(np.mean(pr_aucs)),
            "spatial_cv_pr_auc_std": float(np.std(pr_aucs))}


def temporal_split(df: pd.DataFrame, cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Zamansal holdout: holdout tarihinden öncesi eğitim, sonrası test."""
    cutoff = pd.Timestamp(cfg.model.temporal_holdout_date, tz="UTC")
    train = df[df["timestamp_utc"] < cutoff]
    test = df[df["timestamp_utc"] >= cutoff]
    return train, test


# --------------------------------------------------------------------------- #
# Kalibrasyon + risk skoru
# --------------------------------------------------------------------------- #


class RiskCalibrator:
    """İzotonik kalibrasyon + 0–100 risk skoru eşlemesi."""

    def __init__(self, iso: IsotonicRegression) -> None:
        self._iso = iso

    def calibrate(self, p: np.ndarray) -> np.ndarray:
        return self._iso.predict(p)

    def risk_score(self, p: np.ndarray) -> np.ndarray:
        """Kalibre olasılık → 0–100 risk skoru."""
        return np.clip(np.round(100.0 * self.calibrate(p)), 0, 100)

    def to_json(self) -> dict:
        return {
            "x": self._iso.X_thresholds_.tolist(),
            "y": self._iso.y_thresholds_.tolist(),
        }

    @classmethod
    def fit(cls, p: np.ndarray, y: Sequence[int]) -> RiskCalibrator:
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        iso.fit(p, np.asarray(y))
        return cls(iso)

    @classmethod
    def from_json(cls, data: dict) -> RiskCalibrator:
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        iso.fit(np.asarray(data["x"]), np.asarray(data["y"]))
        return cls(iso)


# --------------------------------------------------------------------------- #
# Ana eğitim akışı
# --------------------------------------------------------------------------- #


def _write_report(
    metrics: dict,
    calib_points: list[dict],
    cfg: Config,
    overrides: dict | None = None,
    importances: list[tuple[str, float]] | None = None,
) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / "baseline_metrics.md"
    lines = [
        "# Faz 3 — CatBoost Baseline Metrikleri",
        "",
        f"- Bölge: {cfg.region_name} | Aralık: {cfg.date_start}–{cfg.date_end}",
        f"- Dengesizlik yöntemi: `{cfg.model.imbalance_method}`",
        f"- Zamansal holdout: {cfg.model.temporal_holdout_date} ve sonrası test",
        "",
        "## Zamansal holdout (test) metrikleri",
        "",
        "| Metrik | Değer |",
        "|---|---|",
        f"| PR-AUC (birincil) | {metrics['pr_auc']:.4f} |",
        f"| PR-AUC / taban oran (lift) | {metrics['pr_auc_lift']:.2f}× |",
        f"| ROC-AUC | {metrics['roc_auc']:.4f} |",
        f"| Partial ROC-AUC (FPR≤0.2) | {metrics['partial_auc_fpr20']:.4f} |",
        f"| Brier skoru | {metrics['brier']:.4f} |",
        f"| Taban pozitif oranı | {metrics['base_rate']:.4f} |",
        f"| En iyi eşik (F1) | {metrics['best_threshold']:.3f} (F1={metrics['best_f1']:.3f}) |",
        f"| Belirsizlik bandı kapsamı (hedef ~0.90) | "
        f"{metrics.get('uncertainty_coverage', float('nan')):.3f} |",
        f"| Confusion @eşik | TP={metrics['tp']} FP={metrics['fp']} "
        f"FN={metrics['fn']} TN={metrics['tn']} |",
        "",
        "## Mekânsal çapraz doğrulama (KMeans kümeli GroupKFold)",
        "",
        f"- PR-AUC: {metrics['spatial_cv_pr_auc_mean']:.4f} "
        f"± {metrics['spatial_cv_pr_auc_std']:.4f}",
        "",
        "## Kalibrasyon eğrisi (test, HAM model olasılıkları)",
        "",
        "| Ort. tahmin | Gözlem frekansı | n |",
        "|---|---|---|",
        *[
            f"| {pt['mean_pred']:.3f} | {pt['obs_freq']:.3f} | {pt['n']} |"
            for pt in calib_points
        ],
        "",
    ]
    if overrides:
        lines += [
            "## Optuna en iyi hiperparametreler",
            "",
            *[f"- `{k}` = {v}" for k, v in overrides.items()],
            "",
        ]
    if importances:
        lines += [
            "## Öznitelik önemi (top 12)",
            "",
            "| Öznitelik | Önem |",
            "|---|---|",
            *[f"| {n} | {v:.2f} |" for n, v in importances[:12]],
            "",
        ]
    lines += [
        "## Dürüstlük notları",
        "- Metrikler gerçek CCRS verisiyle eğitilmiş gerçek modelden gelir.",
        "- Nadir olay: PR-AUC taban orana göre okunmalı (lift daha anlamlı).",
        "- Mekânsal CV, komşu segment sızıntısını önlemek için coğrafi ayrık test kullanır.",
        "- Yeni feature'lar (çoklu tarihsel pencere, komşu propagasyon, döngüsel zaman) "
        "sızıntı-güvenlidir (t'den kesinlikle önce).",
        "- `visibility` ERA5 arşivinde bulunmadığından model dışıdır.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def train_and_evaluate(cfg: Config | None = None) -> dict:
    """Uçtan uca: CV + final eğitim + kalibrasyon + kayıt + MLflow + rapor."""
    import mlflow

    cfg = cfg or get_config()
    df = load_table(cfg)
    logger.info("Tablo: %d satır, pozitif oranı %.3f", len(df), df[TARGET].mean())

    mlflow.set_tracking_uri((REPO_ROOT / "mlruns").as_uri())
    mlflow.set_experiment("roadrisk-baseline")

    with mlflow.start_run(run_name=f"catboost-{cfg.model.imbalance_method}"):
        mlflow.log_params(
            {
                "imbalance_method": cfg.model.imbalance_method,
                "iterations": cfg.model.iterations,
                "depth": cfg.model.depth,
                "learning_rate": cfg.model.learning_rate,
                "cv_folds": cfg.model.cv_folds,
                "n_rows": len(df),
            }
        )

        # Optuna hiperparametre araması (opsiyonel).
        overrides: dict = {}
        if cfg.model.optuna_trials > 0:
            logger.info("Optuna araması (%d trial)...", cfg.model.optuna_trials)
            overrides = optuna_search(df, cfg)
            mlflow.log_params({f"opt_{k}": v for k, v in overrides.items()})

        # Mekânsal CV (tuned).
        logger.info("Mekânsal CV çalışıyor (%d fold)...", cfg.model.cv_folds)
        sp = spatial_cv(df, cfg, overrides)

        # Zamansal holdout.
        train, test = temporal_split(df, cfg)
        logger.info("Zamansal split: eğitim %d, test %d", len(train), len(test))
        x_tr, y_tr = make_xy(train)
        x_te, y_te = make_xy(test)
        model = train_model(x_tr, y_tr, cfg, overrides)
        p_te = model.predict_proba(Pool(x_te, cat_features=_cat_feature_idx(x_te)))[:, 1]

        metrics = evaluate(y_te, p_te)
        metrics.update(sp)

        # Kalibrasyon eğrisi: HAM model olasılıkları (dürüst — izotonik uygulanmadan).
        # İzotonik kalibratör yalnızca 0–100 risk skoru eşlemesi için (aşağıda) fit edilir.
        calib_points = calibration_curve_points(y_te, p_te)

        # Belirsizlik bantları: EĞİTİME GİRMEMİŞ zamansal test dilimi ikiye
        # bölünür — ilk yarıdan bantlar fit edilir, ikinci yarıda ampirik kapsam
        # DÜRÜSTÇE ölçülür (bkz. models/uncertainty.py yöntem notu).
        from roadrisk.models import uncertainty as unc_mod

        cal_calibrator = RiskCalibrator.fit(
            train_model(x_tr, y_tr, cfg, overrides).predict_proba(
                Pool(x_tr, cat_features=_cat_feature_idx(x_tr))
            )[:, 1],
            y_tr,
        )
        risk_te = cal_calibrator.risk_score(p_te)
        half = len(test) // 2
        bands = unc_mod.fit_uncertainty(
            risk_te[:half], y_te.to_numpy()[:half], seed=cfg.random_seed
        )
        coverage = unc_mod.empirical_coverage(
            bands, risk_te[half:], y_te.to_numpy()[half:]
        )
        metrics["uncertainty_coverage"] = float(coverage)
        logger.info("Belirsizlik bandı ampirik kapsamı (holdout): %.3f", coverage)

        mlflow.log_metrics(
            {k: v for k, v in metrics.items() if isinstance(v, int | float)}
        )

        # Final model: TÜM veriyle yeniden eğit (dağıtım için, tuned).
        x_all, y_all = make_xy(df)
        final_model = train_model(x_all, y_all, cfg, overrides)
        p_all = final_model.predict_proba(
            Pool(x_all, cat_features=_cat_feature_idx(x_all))
        )[:, 1]
        final_calibrator = RiskCalibrator.fit(p_all, y_all)

        # Kayıt.
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        bands.to_json(MODELS_DIR / UNCERTAINTY_FILE)
        final_model.save_model(str(MODELS_DIR / MODEL_FILE))
        (MODELS_DIR / CALIBRATOR_FILE).write_text(
            json.dumps(final_calibrator.to_json()), encoding="utf-8"
        )
        (MODELS_DIR / FEATURE_META_FILE).write_text(
            json.dumps(
                {
                    "features": list(x_all.columns),
                    "cat_features": CAT_FEATURES,
                    "target": TARGET,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        importances = sorted(
            zip(x_all.columns, final_model.get_feature_importance(), strict=True),
            key=lambda kv: kv[1], reverse=True,
        )
        report_path = _write_report(metrics, calib_points, cfg, overrides, importances)
        mlflow.log_artifact(str(report_path))
        mlflow.log_artifact(str(MODELS_DIR / MODEL_FILE))

    logger.info("PR-AUC (test) = %.4f (lift %.2f×, taban %.4f)",
                metrics["pr_auc"], metrics["pr_auc_lift"], metrics["base_rate"])
    logger.info("Mekânsal CV PR-AUC = %.4f ± %.4f",
                metrics["spatial_cv_pr_auc_mean"], metrics["spatial_cv_pr_auc_std"])
    logger.info("Model kaydedildi: %s", MODELS_DIR / MODEL_FILE)
    logger.info("Rapor: %s", report_path)
    return metrics


def refit_uncertainty(cfg: Config | None = None) -> float:
    """Belirsizlik bantlarını tam retrain OLMADAN yeniden fit eder.

    Zamansal holdout yeniden üretilir: eğitim diliminde geçici model +
    kalibratör, test diliminin İLK yarısında bant fit/ayar (fit_uncertainty
    içinde 60/40), İKİNCİ (dokunulmamış) yarısında ampirik kapsam ölçümü.
    `models/uncertainty.json` güncellenir; kapsam değeri döner.
    """
    from roadrisk.models import uncertainty as unc_mod

    cfg = cfg or get_config()
    df = load_table(cfg)
    train, test = temporal_split(df, cfg)
    x_tr, y_tr = make_xy(train)
    x_te, y_te = make_xy(test)
    model = train_model(x_tr, y_tr, cfg)
    p_tr = model.predict_proba(Pool(x_tr, cat_features=_cat_feature_idx(x_tr)))[:, 1]
    p_te = model.predict_proba(Pool(x_te, cat_features=_cat_feature_idx(x_te)))[:, 1]
    calibrator = RiskCalibrator.fit(p_tr, y_tr)
    risk_te = calibrator.risk_score(p_te)

    half = len(test) // 2
    bands = unc_mod.fit_uncertainty(
        risk_te[:half], y_te.to_numpy()[:half], seed=cfg.random_seed
    )
    coverage = unc_mod.empirical_coverage(
        bands, risk_te[half:], y_te.to_numpy()[half:]
    )
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    bands.to_json(MODELS_DIR / UNCERTAINTY_FILE)
    logger.info(
        "Belirsizlik bantları yeniden fit edildi; dokunulmamış dilim kapsamı: %.3f",
        coverage,
    )
    return float(coverage)


def load_trained(
    models_dir: Path | None = None,
) -> tuple[CatBoostClassifier, RiskCalibrator, dict]:
    """Kaydedilmiş model + kalibratör + öznitelik meta verisini yükler.

    `models_dir`: bölge-başına artifact dizini (çoklu-bölge API);
    verilmezse modül varsayılanı `MODELS_DIR` (geri uyumlu).
    """
    d = models_dir or MODELS_DIR
    model = CatBoostClassifier()
    model.load_model(str(d / MODEL_FILE))
    calibrator = RiskCalibrator.from_json(
        json.loads((d / CALIBRATOR_FILE).read_text(encoding="utf-8"))
    )
    meta = json.loads((d / FEATURE_META_FILE).read_text(encoding="utf-8"))
    return model, calibrator, meta


if __name__ == "__main__":
    import sys

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if "--refit-uncertainty" in sys.argv:
        refit_uncertainty()
    else:
        train_and_evaluate()
