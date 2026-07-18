"""WP3: Suç TAHMİN modeli (CatBoost) ve tarihsel indeksle dürüst karşılaştırma.

Amaç: "gerçek bir tahmin modeli, zaman-bantlı tarihsel yoğunluk indeksinden
(`crime_index`) daha iyi sıralar mı?" sorusunu AYNI test satırları üzerinde,
uydurma sayı olmadan yanıtlamak.

Tasarım (kaza pipeline'ı ile paralel, katmanlar ortogonal):
- Satırlar `(segment_id, saat)` ile anahtarlanır. Pozitif: o saatte en az bir
  ağırlıklı SFPD olayının en yakın segmente (<= `max_snap_distance_m`) snap
  edildiği satır. Negatifler `build_table._sample_negatives` deseniyle
  pozitiflerin segment + günün-saati dağılımına eşlenerek örneklenir.
- Özellikler yalnız zamansal + yol + SUÇ geçmişi pencereleridir; KAZA ve HAVA
  verisi bilinçli olarak GİRMEZ (suç katmanı kaza katmanından bağımsız kalır).

Sızıntı (leakage) güvenliği:
    Tüm `hist_crime_*` ve `neigh_crime_30d` sayaçları satırın zaman damgasından
    KESİNLİKLE önceki olaylarla hesaplanır (`incident_dt_utc < t`,
    searchsorted `side="left"`); t anındaki veya sonraki olay asla sayılmaz.

DÜRÜSTLÜK: Buradaki tüm metrikler gerçekten eğitilmiş modelden gelir; sonuç ne
çıkarsa rapora aynen yazılır. Servis varsayılanı `crime.serve_model: false`
olduğundan API/rota maliyeti indeksi kullanmaya devam eder.

Kullanım:
    uv run python -m roadrisk.models.crime_model
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score

from roadrisk.config import Config, get_config
from roadrisk.data import crime as crime_mod
from roadrisk.features import build_table, crime_index, map_match
from roadrisk.features.adjacency import neighbor_map
from roadrisk.models import baseline

if TYPE_CHECKING:
    import geopandas as gpd

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = REPO_ROOT / "models"
REPORTS_DIR = REPO_ROOT / "reports"

CRIME_MODEL_TABLE_PARQUET = "crime_model_table.parquet"
CRIME_MODEL_FILE = "crime_catboost.cbm"
CRIME_META_FILE = "crime_model_meta.json"
CRIME_REPORT_FILE = "crime_layer.md"

TARGET = "crime_occurred"
# Modelden HARİÇ tutulanlar: kimlik/zaman, hedefle eşdeğer sayaç (crime_count)
# ve ham konum (baseline ile aynı gerekçe: segment ezberi yerine sinyal).
_EXCLUDE = {TARGET, "crime_count", "segment_id", "timestamp_utc", "seg_lat", "seg_lon"}

#: Zamansal holdout: eğitim < TRAIN_CUTOFF, test = H1 2023 (veri 2023-06-30'da biter).
TRAIN_CUTOFF = "2023-01-01"
TEST_END = "2023-07-01"

#: Suç geçmişi pencereleri (gün) — kaza pipeline'ındaki pencerelerle aynı.
_HIST_WINDOWS = (7, 30, 90, 365)

_METRIC_CRS = "EPSG:32610"  # UTM 10N — SF için metre cinsinden doğru


# --------------------------------------------------------------------------- #
# Snap + pozitif/negatif örnekleme
# --------------------------------------------------------------------------- #


def snap_crime_to_segments(cfg: Config, segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Her suç olayını en yakın segmente bağlar (max `cfg.max_snap_distance_m`).

    `map_match`'teki en-yakın-kenar deseninin GeoPandas karşılığı:
    metrik CRS'te `sjoin_nearest` + mesafe üst sınırı. Üst sınırı aşan olaylar
    elenir; eşleşme oranı loglanır.
    """
    import geopandas as gpd

    crime = crime_mod.load_crime(cfg)
    seg_m = segments[["segment_id", "geometry"]].to_crs(_METRIC_CRS)
    crime_m = crime.to_crs(_METRIC_CRS)
    snapped = gpd.sjoin_nearest(
        crime_m,
        seg_m,
        how="inner",
        max_distance=cfg.max_snap_distance_m,
        distance_col="snap_dist_m",
    )
    # sjoin_nearest eşit mesafede birden çok segment döndürebilir → ilkini tut.
    snapped = snapped[~snapped.index.duplicated(keep="first")]
    n_total = len(crime)
    logger.info(
        "Suç snap: %d/%d olay <= %.0f m'ye bağlandı (oran %.1f%%)",
        len(snapped), n_total, cfg.max_snap_distance_m,
        100.0 * len(snapped) / max(n_total, 1),
    )
    return pd.DataFrame(snapped.drop(columns=["geometry", "index_right"]))


def _positives(snapped: pd.DataFrame) -> pd.DataFrame:
    """Snap edilmiş olayları (segment_id, saat) pozitiflerine indirger.

    Aynı segment-saatteki birden çok olay TEK pozitif satırdır
    (`crime_count` olay sayısını taşır; feature olarak KULLANILMAZ).
    """
    df = snapped.copy()
    df["timestamp_utc"] = df["incident_dt_utc"].dt.floor("h")
    grp = (
        df.groupby(["segment_id", "timestamp_utc"], as_index=False)
        .size()
        .rename(columns={"size": "crime_count"})
    )
    grp["crime_occurred"] = 1
    return grp


def _sample_negatives(
    positives: pd.DataFrame,
    cfg: Config,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Negatifleri `build_table._sample_negatives` ile örnekler.

    Suç modeli BİLİNÇLİ olarak segment-eşlenmiş tasarımı kullanır (koşullu
    "bu segment ne zaman suç-yoğun?" sorusu; indeks kıyası bu tasarım üzerinde
    raporlandı) — kaza modelinin `random` varsayılanından bağımsızdır. Oran
    `cfg.neg_pos_ratio`. Kolonlar suç hedefine yeniden adlandırılır.
    """
    matched_cfg = cfg.model_copy(update={"neg_sampling": "segment_matched"})
    neg = build_table._sample_negatives(positives, matched_cfg, rng)
    return neg.rename(
        columns={"crash_count": "crime_count", "crash_occurred": "crime_occurred"}
    )


# --------------------------------------------------------------------------- #
# Sızıntı-güvenli suç geçmişi öznitelikleri
# --------------------------------------------------------------------------- #


def _naive_utc(values: pd.Series | pd.DatetimeIndex) -> np.ndarray:
    """tz-bilinçli zaman serisini naive-UTC datetime64[ns] dizisine çevirir."""
    idx = pd.DatetimeIndex(values)
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    return idx.to_numpy()


def _event_arrays(events: pd.DataFrame) -> dict[str, np.ndarray]:
    """Segment başına sıralı olay zaman damgaları (naive-UTC datetime64)."""
    return {
        seg: np.sort(_naive_utc(grp["incident_dt_utc"]))
        for seg, grp in events.groupby("segment_id")
    }


def _hist_window_counts(
    seg_ids: np.ndarray,
    ts: np.ndarray,
    event_arrays: dict[str, np.ndarray],
    windows: tuple[int, ...],
) -> dict[object, np.ndarray]:
    """Her (segment, t) için t'den KESİNLİKLE önceki olay sayıları (vektörize).

    Segment bazında gruplanır ve `searchsorted(side="left")` toplu uygulanır;
    böylece t anındaki olaylar hiçbir zaman sayılmaz (kaza pipeline'ındaki
    `_hist_counts` ile aynı yarı-açık `[t-w, t)` penceresi).

    Returns:
        {'all': tüm geçmiş, w: son w gün} → int64 diziler (satır sırasında).
    """
    n = len(seg_ids)
    out: dict[object, np.ndarray] = {"all": np.zeros(n, np.int64)}
    for w in windows:
        out[w] = np.zeros(n, np.int64)
    indices = pd.DataFrame({"seg": seg_ids}).groupby("seg").indices
    for seg, idx in indices.items():
        times = event_arrays.get(seg)
        if times is None:
            continue
        t = ts[idx]
        before = np.searchsorted(times, t, side="left")
        out["all"][idx] = before
        for w in windows:
            wd = np.timedelta64(w, "D")
            out[w][idx] = before - np.searchsorted(times, t - wd, side="left")
    return out


def _add_crime_history(df: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Sızıntı-güvenli çoklu-pencere suç geçmişi sayaçları (t'den önce)."""
    arrays = _event_arrays(events)
    seg = df["segment_id"].to_numpy()
    ts = _naive_utc(df["timestamp_utc"])
    counts = _hist_window_counts(seg, ts, arrays, _HIST_WINDOWS)
    df["hist_crime_count"] = counts["all"]
    for w in _HIST_WINDOWS:
        df[f"hist_crime_{w}d"] = counts[w]
    return df


def _add_neighbor_crime(
    df: pd.DataFrame, segments: pd.DataFrame, events: pd.DataFrame
) -> pd.DataFrame:
    """Komşu segmentlerin son 30 günlük suç sayısı (sızıntı-güvenli propagasyon).

    Her (segment, t) için, kavşak komşularının t'den önceki 30 günlük olay
    sayıları toplanır (`adjacency.neighbor_map`). Satır→komşu genişletmesi
    merge ile vektörize edilir.
    """
    nbrs = neighbor_map(segments)
    arrays = _event_arrays(events)
    edges = pd.DataFrame(
        [
            (seg, nb)
            for seg, nb_list in nbrs.items()
            for nb in nb_list
            if nb in arrays  # yalnızca olaylı komşular katkı verir
        ],
        columns=["segment_id", "neighbor_id"],
    )
    ts = _naive_utc(df["timestamp_utc"])
    exp = (
        df[["segment_id"]]
        .assign(row=np.arange(len(df)))
        .merge(edges, on="segment_id", how="inner")
    )
    neigh_30d = np.zeros(len(df), np.int64)
    if len(exp):
        rows = exp["row"].to_numpy()
        counts = _hist_window_counts(
            exp["neighbor_id"].to_numpy(), ts[rows], arrays, (30,)
        )
        np.add.at(neigh_30d, rows, counts[30])
    df["neigh_crime_30d"] = neigh_30d
    return df


# --------------------------------------------------------------------------- #
# Tablo üretimi
# --------------------------------------------------------------------------- #


def build_crime_table(cfg: Config | None = None) -> pd.DataFrame:
    """Suç modelleme tablosunu uçtan uca üretir ve processed'e kaydeder.

    Öznitelikler: zamansal (`build_table._add_temporal`), yol
    (`build_table._add_road`), suç geçmişi pencereleri ve komşu suç sinyali.
    KAZA ve HAVA verisi bilinçli olarak eklenmez (katmanlar ortogonal).
    """
    import geopandas as gpd

    cfg = cfg or get_config()
    rng = np.random.default_rng(cfg.random_seed)

    seg_path = cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    if not seg_path.exists():
        raise FileNotFoundError(f"Segment tablosu yok: {seg_path}. Önce map_match.")
    segments = gpd.read_parquet(seg_path)

    snapped = snap_crime_to_segments(cfg, segments)
    positives = _positives(snapped)
    negatives = _sample_negatives(positives, cfg, rng)
    logger.info(
        "Pozitif: %d, Negatif: %d (oran ~%.1f)",
        len(positives), len(negatives), len(negatives) / max(len(positives), 1),
    )

    table = pd.concat([positives, negatives], ignore_index=True)
    table = build_table._add_temporal(table, cfg)
    table = build_table._add_road(table, segments)
    table = _add_crime_history(table, snapped)
    table = _add_neighbor_crime(table, segments, snapped)

    # Karıştır (deterministik).
    table = table.sample(frac=1.0, random_state=cfg.random_seed).reset_index(drop=True)

    path = cfg.paths.resolved("processed") / CRIME_MODEL_TABLE_PARQUET
    table.to_parquet(path)
    logger.info("Suç modelleme tablosu yazıldı: %s (%d satır)", path, len(table))
    logger.info("Pozitif oranı (class balance): %.3f", table[TARGET].mean())
    return table


# --------------------------------------------------------------------------- #
# Eğitim + değerlendirme
# --------------------------------------------------------------------------- #


def feature_columns(df: pd.DataFrame) -> list[str]:
    """Özellik olarak kullanılacak kolonlar (hariç tutulanlar çıkarılmış)."""
    return [c for c in df.columns if c not in _EXCLUDE]


def temporal_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Zamansal holdout: eğitim < TRAIN_CUTOFF, test [TRAIN_CUTOFF, TEST_END)."""
    cutoff = pd.Timestamp(TRAIN_CUTOFF, tz="UTC")
    end = pd.Timestamp(TEST_END, tz="UTC")
    train = df[df["timestamp_utc"] < cutoff]
    test = df[(df["timestamp_utc"] >= cutoff) & (df["timestamp_utc"] < end)]
    return train, test


def _crime_catboost_params(cfg: Config) -> dict:
    """Mütevazı CatBoost parametreleri (baseline `_catboost_params` deseni)."""
    return {
        "iterations": 400,
        "depth": 6,
        "learning_rate": 0.05,
        "loss_function": "Logloss",
        "eval_metric": "PRAUC",
        "auto_class_weights": "Balanced",
        "random_seed": cfg.random_seed,
        "verbose": False,
    }


def train_crime_model(
    cfg: Config | None = None, table: pd.DataFrame | None = None
) -> tuple[CatBoostClassifier, pd.DataFrame, dict]:
    """Suç modelini zamansal holdout ile eğitir, değerlendirir ve kaydeder.

    Returns:
        (model, test satırları + `p_model` kolonu, metrik sözlüğü).
    """
    cfg = cfg or get_config()
    if table is None:
        path = cfg.paths.resolved("processed") / CRIME_MODEL_TABLE_PARQUET
        if not path.exists():
            raise FileNotFoundError(f"Suç tablosu yok: {path}. Önce build_crime_table.")
        table = pd.read_parquet(path)

    train, test = temporal_split(table)
    logger.info("Zamansal split: eğitim %d, test %d", len(train), len(test))
    feats = feature_columns(table)

    x_tr = baseline.prepare_x(train, feats)
    y_tr = train[TARGET].astype(int)
    x_te = baseline.prepare_x(test, feats)
    y_te = test[TARGET].astype(int)
    cat_idx = [i for i, c in enumerate(x_tr.columns) if c in baseline.CAT_FEATURES]

    model = CatBoostClassifier(**_crime_catboost_params(cfg))
    model.fit(Pool(x_tr, y_tr, cat_features=cat_idx))
    p = model.predict_proba(Pool(x_te, cat_features=cat_idx))[:, 1]

    base_rate = float(y_te.mean())
    pr_auc = float(average_precision_score(y_te, p))
    metrics = {
        "pr_auc": pr_auc,
        "roc_auc": float(roc_auc_score(y_te, p)),
        "base_rate": base_rate,
        "pr_auc_lift": pr_auc / base_rate if base_rate else float("nan"),
        "n_train": int(len(train)),
        "n_test": int(len(test)),
        "train_cutoff": TRAIN_CUTOFF,
        "test_end": TEST_END,
    }
    logger.info(
        "Suç modeli (test): PR-AUC=%.4f (taban %.4f, lift %.2fx), ROC-AUC=%.4f",
        metrics["pr_auc"], base_rate, metrics["pr_auc_lift"], metrics["roc_auc"],
    )

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model.save_model(str(MODELS_DIR / CRIME_MODEL_FILE))
    (MODELS_DIR / CRIME_META_FILE).write_text(
        json.dumps(
            {
                "features": list(x_tr.columns),
                "cat_features": [c for c in x_tr.columns if c in baseline.CAT_FEATURES],
                "target": TARGET,
                "metrics": metrics,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("Model kaydedildi: %s", MODELS_DIR / CRIME_MODEL_FILE)

    test_out = test.copy()
    test_out["p_model"] = p
    return model, test_out, metrics


def compare_with_index(cfg: Config, test_df: pd.DataFrame) -> dict:
    """AYNI test satırlarında indeksin sıralama gücünü ölçer + Spearman.

    Her test satırına, `(segment_id, bant)` anahtarıyla `crime_index`
    yoğunluğu (`crime_density`) skor olarak atanır (indekste olmayan çift → 0)
    ve model ile aynı etiketler üzerinde PR-AUC / ROC-AUC hesaplanır. Ayrıca
    segment düzeyinde ortalama model skoru ile ortalama indeks yoğunluğunun
    Spearman korelasyonu raporlanır (mekânsal uyum).
    """
    idx_path = cfg.paths.resolved("processed") / crime_index.CRIME_INDEX_PARQUET
    if not idx_path.exists():
        raise FileNotFoundError(f"Suç indeksi yok: {idx_path}. Önce build_crime_index.")
    idx = pd.read_parquet(idx_path)

    t = test_df[["segment_id", TARGET, "p_model", "hour", "is_weekend"]].copy()
    t["band"] = crime_index._band_keys(t["hour"], t["is_weekend"]).to_numpy()
    t = t.merge(
        idx[["segment_id", "band", "crime_density"]],
        on=["segment_id", "band"],
        how="left",
    )
    t["crime_density"] = t["crime_density"].fillna(0.0)

    y = t[TARGET].astype(int).to_numpy()
    base_rate = float(y.mean())
    index_pr_auc = float(average_precision_score(y, t["crime_density"]))
    seg = t.groupby("segment_id").agg(
        model_mean=("p_model", "mean"), index_mean=("crime_density", "mean")
    )
    rho, pval = spearmanr(seg["model_mean"], seg["index_mean"])
    out = {
        "index_pr_auc": index_pr_auc,
        "index_roc_auc": float(roc_auc_score(y, t["crime_density"])),
        "index_pr_auc_lift": index_pr_auc / base_rate if base_rate else float("nan"),
        "spearman_segment_rho": float(rho),
        "spearman_segment_pval": float(pval),
        "n_segments": int(len(seg)),
    }
    logger.info(
        "İndeks (aynı test): PR-AUC=%.4f (lift %.2fx), ROC-AUC=%.4f | Spearman rho=%.3f",
        out["index_pr_auc"], out["index_pr_auc_lift"], out["index_roc_auc"], rho,
    )
    return out


# --------------------------------------------------------------------------- #
# Rapor
# --------------------------------------------------------------------------- #


def _conclusion_lines(m: dict, c: dict) -> list[str]:
    """Sonuca göre dürüst değerlendirme paragrafı (sayılar gerçek metriklerden)."""
    diff = m["pr_auc"] - c["index_pr_auc"]
    if diff > 0.02:
        verdict = (
            f"Bu test kesitinde **model indeksi geçti** "
            f"(PR-AUC {m['pr_auc']:.4f} vs {c['index_pr_auc']:.4f}; lift "
            f"{m['pr_auc_lift']:.2f}x vs {c['index_pr_auc_lift']:.2f}x). Fark büyük "
            "ölçüde sızıntı-güvenli suç geçmişi pencerelerinden gelir: model, aynı "
            "segmentin YAKIN geçmişteki olay temposunu görürken indeks yalnızca tüm "
            "dönemin ortalama yoğunluğunu görür. Yine de mutlak ayrım gücü "
            f"mütevazıdır (model ROC-AUC {m['roc_auc']:.4f}): segment + günün-saati "
            "dağılımı eşlenmiş bu örnekleme tasarımında geriye kalan öğrenilebilir "
            "sinyal (tarih/tempo dinamiği) sınırlıdır."
        )
    elif diff < -0.02:
        verdict = (
            f"Bu test kesitinde **indeks modeli geçti** "
            f"(PR-AUC {c['index_pr_auc']:.4f} vs {m['pr_auc']:.4f}). "
            "Suç kronik olarak kümelendiği için tarihsel yoğunluk tek başına güçlü "
            "bir sıralayıcıdır; model ek dinamik sinyalden yeterince yararlanamamıştır."
        )
    else:
        verdict = (
            f"Bu test kesitinde model ile indeks **başa baş** sayılır "
            f"(PR-AUC {m['pr_auc']:.4f} vs {c['index_pr_auc']:.4f}). "
            "Suç kronik kümelendiği için beklenti de buydu: tarihsel yoğunluk, "
            "sıralama gücünün büyük kısmını tek başına taşır."
        )
    rho = c["spearman_segment_rho"]
    if abs(rho) < 0.2:
        spearman_txt = (
            f"Segment-düzeyi Spearman korelasyonu pratikte sıfırdır "
            f"(rho={rho:.3f}, n={c['n_segments']} segment). Bu, iki yöntemin "
            "çeliştiği anlamına GELMEZ: örnekleme tasarımı segment kimlik sinyalini "
            "nötrleştirdiği için modelin bu satırlardaki segment-ortalama skoru "
            "kronik yoğunluğu izlemek zorunda değildir — model yakın-geçmiş "
            "TEMPOYU, indeks KRONİK seviyeyi ölçer; iki eksen bu kesitte bağımsız "
            "çıkmıştır."
        )
    elif rho > 0:
        spearman_txt = (
            f"Segment-düzeyi Spearman korelasyonu pozitiftir (rho={rho:.3f}, "
            f"n={c['n_segments']} segment): iki yöntem mekânsal sıralamada büyük "
            "ölçüde uyuşur."
        )
    else:
        spearman_txt = (
            f"Segment-düzeyi Spearman korelasyonu belirgin NEGATİFTİR "
            f"(rho={rho:.3f}, n={c['n_segments']} segment): iki yöntem mekânsal "
            "sıralamada ters düşer; bu bulgu daha derin inceleme gerektirir."
        )
    return [
        "## Dürüst değerlendirme",
        "",
        verdict,
        "",
        "Önemli örnekleme uyarısı: negatifler pozitiflerin **segment + günün-saati** "
        "dağılımına eşlenerek örneklendiği için \"hangi segment\" sinyalinin büyük "
        "kısmı bu karşılaştırmada bilinçli olarak nötrleştirilmiştir. İndeksin asıl "
        "gücü (kronik mekânsal kümelenme) bu tasarımda kısmen görünmez; indeksin "
        "satır düzeyinde ayrımı çoğunlukla bant (saat dilimi × hafta içi/sonu) "
        "farklarından gelir. Bu nedenle satır-düzeyi PR-AUC tek başına \"indeks "
        "işe yaramaz\" anlamına gelmez.",
        "",
        spearman_txt,
        "",
    ]


def _write_report(m: dict, c: dict, cfg: Config) -> Path:
    """Türkçe karşılaştırma raporunu `reports/crime_layer.md` olarak yazar."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / CRIME_REPORT_FILE
    lines = [
        "# Suç Katmanı — Tarihsel İndeks vs Tahmin Modeli (WP3)",
        "",
        f"- Bölge: {cfg.region_name} | Veri aralığı: {cfg.date_start}–{cfg.date_end}",
        f"- Zamansal holdout: eğitim < {m['train_cutoff']}, test H1 2023 "
        f"({m['train_cutoff']} – {m['test_end']})",
        f"- Eğitim satırı: {m['n_train']:,} | Test satırı: {m['n_test']:,}",
        "",
        "## Yöntem özeti",
        "",
        "| | Tarihsel indeks (`crime_index`) | Tahmin modeli (`crime_model`) |",
        "|---|---|---|",
        "| Ne yapar | Geçmiş olayların kategori-ağırlıklı Gauss kernel yoğunluğunun "
        "bant içi yüzdelik sırası (0-100) | CatBoost sınıflandırıcı: "
        "P(saat içinde >=1 ağırlıklı olay) |",
        "| Zaman çözünürlüğü | 12 bant (6 saat dilimi × hafta içi/sonu) | Saatlik |",
        "| Girdi | Yalnız geçmiş olay konum/zamanları | Zamansal + yol + sızıntı-güvenli "
        "suç geçmişi pencereleri + komşu suç (kaza/hava GİRMEZ) |",
        "| İddia | Tahmin DEĞİL, tarihsel yoğunluk beyanı | Gerçek tahmin modeli |",
        "",
        "Her iki yöntem de AYNI test satırları (H1 2023) üzerinde skorlanmıştır; "
        "indeksin skoru satırın `(segment_id, bant)` çiftindeki `crime_density` "
        "değeridir.",
        "",
        "## Test metrikleri (H1 2023, aynı satırlar)",
        "",
        "| Metrik | Model (CatBoost) | İndeks (tarihsel yoğunluk) |",
        "|---|---|---|",
        f"| PR-AUC | {m['pr_auc']:.4f} | {c['index_pr_auc']:.4f} |",
        f"| PR-AUC / taban (lift) | {m['pr_auc_lift']:.2f}x | "
        f"{c['index_pr_auc_lift']:.2f}x |",
        f"| ROC-AUC | {m['roc_auc']:.4f} | {c['index_roc_auc']:.4f} |",
        f"| Taban pozitif oranı | {m['base_rate']:.4f} | {m['base_rate']:.4f} |",
        "",
        "Segment-düzeyi Spearman (test segmentlerinde ort. model skoru vs "
        f"ort. indeks yoğunluğu): **rho = {c['spearman_segment_rho']:.3f}** "
        f"(p={c['spearman_segment_pval']:.2e}, n={c['n_segments']}). Yorum için "
        "aşağıdaki dürüst değerlendirmeye bakınız.",
        "",
        *_conclusion_lines(m, c),
        "## Neden varsayılan olarak İNDEKS servis ediliyor?",
        "",
        "- **Dürüst beyan:** indeks bir olasılık iddia etmez; \"geçmişte burada, bu "
        "saat bandında yoğun olay kaydedildi\" der. UI/API etiketi bunu açıkça "
        "belirtir (`/crime/meta`). Model çıktısı ise kalibrasyon, izleme ve "
        "yeniden eğitim disiplini gerektiren bir olasılıktır.",
        "- **Basitlik ve kararlılık:** indeks deterministiktir, sürüm/deploy yükü "
        "yoktur ve rota maliyetinde bant bazlı O(1) sorgulanır.",
        "- **Etik temkin:** suç verisi raporlama yanlılığı taşır; \"tahmin\" olarak "
        "sunmak yanlılığı otorite kazandırarak büyütebilir. Tarihsel indeks bu "
        "iddiayı bilinçli olarak sınırlar.",
        "- Model çıktısını servis etmek isteyen kurulumlar için `config.yaml` "
        "içindeki **`crime.serve_model: true`** bayrağı ayrılmıştır (varsayılan "
        "`false`); eğitilmiş model `models/crime_catboost.cbm` olarak hazırdır.",
        "",
        "## v3 opsiyonu",
        "",
        "- Suç modelini kaza modeliyle ortak bir çok-görevli (multi-task) STGNN "
        "gövdesinde birleştirmek: segment grafı üzerinde mekânsal yayılım + saatlik "
        "dinamik; suç ve kaza başları ayrı kalibre edilir.",
        "- İndeks + model hibrit skoru (ör. indeks tabanı üzerine modelin kısa-vadeli "
        "sapma düzeltmesi) ve karar eşiklerinin persona bazında ayarlanması.",
        "- Karşılaştırmayı segment-dengeli negatif örnekleme ile tekrarlayıp indeksin "
        "kronik-mekânsal gücünü de ayrıca ölçmek.",
        "",
        "## Dürüstlük notları",
        "",
        "- Tüm sayılar bu depoda eğitilmiş gerçek modelden ve gerçek SFPD verisinden "
        "gelir; hiçbir metrik elle yazılmamıştır (üreten kod: "
        "`src/roadrisk/models/crime_model.py`).",
        "- `hist_crime_*` ve `neigh_crime_30d` sayaçları t'den KESİNLİKLE önceki "
        "olayları sayar (testle doğrulanır: `tests/test_crime_model.py`).",
        "- Kaza ve hava verisi bu modele bilinçli olarak GİRMEZ; katmanlar ortogonal "
        "tutulur.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Rapor yazıldı: %s", path)
    return path


class CrimeModelService:
    """(segment, t) → 0-100 suç skoru — CatBoost TAHMİN MODELİ servis modu.

    `CrimeIndex` ile aynı arayüz (`risk`, `risk_by_segment`, `meta`); yalnız
    `cfg.crime.serve_model: true` iken lifespan bunu seçer. Skor, o saatteki
    tüm-segment tahminlerinin YÜZDELİK sırasıdır (0-100, göreli) — indeksle
    aynı ölçek, ama kaynak gerçek modeldir ve `meta.method` bunu beyan eder.
    """

    def __init__(self, model, features: list[str], cat_features: list[str],
                 segments, snapped: pd.DataFrame, cfg: Config) -> None:  # noqa: ANN001
        self._model = model
        self._features = features
        self._cat = cat_features
        self._segments = segments
        self._snapped = snapped
        self._cfg = cfg
        self._cache: dict[str, dict[str, int]] = {}

    @classmethod
    def load(cls, cfg: Config, segments) -> CrimeModelService | None:  # noqa: ANN001
        """Model + meta + snap edilmiş olayları yükler; artifact yoksa None."""
        from catboost import CatBoostClassifier

        path = MODELS_DIR / CRIME_MODEL_FILE
        meta_path = MODELS_DIR / CRIME_META_FILE
        if not path.exists() or not meta_path.exists():
            logger.warning("Suç modeli artifact'ı yok (%s); model servis modu kapalı.", path)
            return None
        model = CatBoostClassifier()
        model.load_model(str(path))
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        snapped = snap_crime_to_segments(cfg, segments)
        logger.info("CrimeModelService yüklendi (%d öznitelik).", len(meta["features"]))
        return cls(model, meta["features"], meta.get("cat_features", []),
                   segments, snapped, cfg)

    def _score_all(self, t: pd.Timestamp) -> dict[str, int]:
        from catboost import Pool
        from scipy.stats import rankdata

        from roadrisk.models import baseline

        key = pd.Timestamp(t).floor("h").isoformat()
        if key in self._cache:
            return self._cache[key]
        sids = self._segments["segment_id"].tolist()
        base = pd.DataFrame({"segment_id": sids, "timestamp_utc": pd.Timestamp(t).floor("h")})
        base["timestamp_utc"] = pd.to_datetime(base["timestamp_utc"], utc=True)
        base = build_table._add_temporal(base, self._cfg)
        base = build_table._add_road(base, self._segments)
        base = _add_crime_history(base, self._snapped)
        base = _add_neighbor_crime(base, self._segments, self._snapped)
        x = baseline.prepare_x(base, self._features)
        cat_idx = [i for i, c in enumerate(x.columns) if c in self._cat]
        prob = self._model.predict_proba(Pool(x, cat_features=cat_idx))[:, 1]
        pct = np.round(rankdata(prob, method="average") / len(prob) * 100.0).astype(int)
        result = dict(zip(sids, (int(v) for v in pct), strict=True))
        self._cache[key] = result
        if len(self._cache) > 32:
            self._cache.pop(next(iter(self._cache)))
        return result

    def risk(self, segment_id: str, t: pd.Timestamp) -> int:
        return self._score_all(t).get(segment_id, 0)

    def risk_by_segment(self, t: pd.Timestamp) -> dict[str, int]:
        return self._score_all(t)

    def meta(self) -> dict:
        return {
            "method": "catboost_model",
            "label_tr": "Suç tahmini (model)",
            "description": (
                "CatBoost suç tahmin modelinin saatlik tüm-segment skorlarının "
                "yüzdelik sırası (0-100, göreli). Gerçek eğitilmiş modeldir; "
                "kıyas ve gerekçe için reports/crime_layer.md."
            ),
            "bands": [],
        }


def _update_meta_with_comparison(c: dict) -> None:
    """Kayıtlı model meta dosyasına indeks karşılaştırma metriklerini ekler."""
    meta_path = MODELS_DIR / CRIME_META_FILE
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["index_comparison"] = c
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    config = get_config()
    crime_table = build_crime_table(config)
    _, test_rows, model_metrics = train_crime_model(config, crime_table)
    cmp_metrics = compare_with_index(config, test_rows)
    _update_meta_with_comparison(cmp_metrics)
    report_path = _write_report(model_metrics, cmp_metrics, config)
    logger.info(
        "Özet — model PR-AUC=%.4f vs indeks PR-AUC=%.4f | Spearman rho=%.3f | rapor: %s",
        model_metrics["pr_auc"], cmp_metrics["index_pr_auc"],
        cmp_metrics["spearman_segment_rho"], report_path,
    )
