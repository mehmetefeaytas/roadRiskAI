"""WP6: Backtest motoru — rolling-origin değerlendirme, model vs klasik hotspot.

Belediye satış sorusu: "proaktif model, reaktif hotspot analizini geçiyor mu?"
Her ay `M` için yalnızca `M` başlangıcından ÖNCEKİ veriyle model eğitilir,
ay içindeki GERÇEK kazalar (matched_crashes) üzerinden Top-N listeleri
değerlendirilir. DÜRÜSTLÜK MUTLAK: metrik uydurulmaz; model kaybederse
kaybettiği yazılır ve nedeni raporda tartışılır.

Sızıntı (leakage) kuralları:
    * Eğitim satırları: `model_table.timestamp_utc < M başlangıcı`.
    * Tarihsel feature'lar (hist_*, neigh_*): skorlama çerçevesine yalnızca
      `crash_dt_utc < M başlangıcı` kazaları verilir — ay içi bilgi sızmaz.
    * Gerçekleşme (ground truth): model_table'dan DEĞİL (örneklemeli olduğu
      için), `matched_crashes.parquet` içindeki ay-içi gerçek kazalardan ölçülür.

Metrik paydası: `data/processed/segments.parquet` içindeki TOPLAM segment
sayısıdır (model_table'daki değil) — rastgele seçim kıyası dürüst olsun diye.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from roadrisk.config import Config, get_config
from roadrisk.data import weather as weather_mod
from roadrisk.data.exposure import _add_exposure, load_exposure
from roadrisk.features import build_table, map_match
from roadrisk.features.poi import _add_poi, load_poi
from roadrisk.models import baseline

if TYPE_CHECKING:
    import geopandas as gpd
    from catboost import CatBoostClassifier

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORTS_DIR = REPO_ROOT / "reports"
BACKTEST_JSON = "backtest.json"
BACKTEST_MD = "backtest.md"

# Varsayılan değerlendirme penceresi: 12 ay (2022-07 … 2023-06).
DEFAULT_MONTHS: list[str] = [
    p.strftime("%Y-%m") for p in pd.period_range("2022-07", "2023-06", freq="M")
]
# Temsilî günün saat profili (yerel saat): gece / sabah zirvesi / öğle / akşam zirvesi.
_REP_HOURS = (2, 8, 13, 18)
_LOCAL_TZ = "America/Los_Angeles"
# Klasik hotspot penceresi: ay başlangıcından geriye son 3 yıl.
_HOTSPOT_LOOKBACK_DAYS = 3 * 365
# Emerging-risk tanımı: son 365 günde SIFIR kaza + model Top-N'inde.
_EMERGING_WINDOW_DAYS = 365
# Geçici (aylık) modeller hafif tutulur; Optuna KAPALI.
_BACKTEST_OVERRIDES = {"iterations": 300}


# --------------------------------------------------------------------------- #
# Saf yardımcılar (ağsız, test edilebilir)
# --------------------------------------------------------------------------- #


def _parse_months(spec: str) -> list[str]:
    """Ay listesi ayrıştırır: '2023-01:2023-06' aralığı veya '2023-01,2023-03'."""
    spec = spec.strip()
    if ":" in spec:
        start, end = spec.split(":", 1)
        periods = pd.period_range(start.strip(), end.strip(), freq="M")
        if len(periods) == 0:
            raise ValueError(f"Boş ay aralığı: {spec}")
        return [p.strftime("%Y-%m") for p in periods]
    return [pd.Period(part.strip(), freq="M").strftime("%Y-%m") for part in spec.split(",")]


def _month_bounds(month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Ayın [başlangıç, bitiş) UTC sınırlarını döner."""
    start = pd.Timestamp(f"{month}-01", tz="UTC")
    return start, start + pd.DateOffset(months=1)


def _matched_before(matched: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """SIZINTI KURALI: yalnız `crash_dt_utc < cutoff` kazalarını döner."""
    return matched[matched["crash_dt_utc"] < cutoff]


def _training_slice(table: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """Eğitim dilimi: yalnız `timestamp_utc < cutoff` satırları (ay dahil edilmez)."""
    return table[table["timestamp_utc"] < cutoff]


def _month_crashes(matched: pd.DataFrame, month: str) -> pd.DataFrame:
    """Ay içindeki gerçek kazalar (ground truth) — matched_crashes'ten."""
    start, end = _month_bounds(month)
    return matched[(matched["crash_dt_utc"] >= start) & (matched["crash_dt_utc"] < end)]


def _hotspot_topn(
    matched_before: pd.DataFrame,
    month_start: pd.Timestamp,
    top_n: int,
    lookback_days: int = _HOTSPOT_LOOKBACK_DAYS,
) -> list[str]:
    """Klasik (reaktif) hotspot listesi: son `lookback_days` içindeki kaza
    SAYIMI en yüksek N segment. Girdi `matched_before` zaten ay öncesine
    filtrelenmiş olmalıdır; pencere başlangıcı burada ayrıca uygulanır.
    """
    window_start = month_start - pd.Timedelta(days=lookback_days)
    window = matched_before[matched_before["crash_dt_utc"] >= window_start]
    counts = window.groupby("segment_id").size().reset_index(name="n")
    # Eşitlikte segment_id'ye göre sıralama → deterministik liste.
    counts = counts.sort_values(["n", "segment_id"], ascending=[False, True])
    return counts["segment_id"].head(top_n).tolist()


def _evaluate_topn(
    top_ids: list[str],
    month_crashes: pd.DataFrame,
    severity_weights: dict[str, float],
    n_total_segments: int,
) -> dict:
    """Bir Top-N listesinin ay-içi gerçekleşmeye karşı saf metrikleri.

    * ``hit_rate``: Top-N segmentlerinden ay içinde en az 1 kaza alanların oranı.
    * ``crash_capture_pct``: ay kazalarının Top-N segmentlerine düşen yüzdesi.
    * ``ksi_capture_pct``: severity_weights ile ağırlıklı yakalanan yüzde.
    * ``lift_vs_random``: yakalama payı / (N / toplam segment) — rastgele N
      segment seçmeye göre kaç kat iyi.
    """
    top = set(top_ids)
    n = len(top_ids)
    total = len(month_crashes)
    random_share = n / n_total_segments if n_total_segments else float("nan")
    if total == 0 or n == 0:
        return {
            "hit_rate": 0.0,
            "hit_segments": 0,
            "crashes_total": total,
            "crashes_captured": 0,
            "crash_capture_pct": 0.0,
            "ksi_total": 0.0,
            "ksi_captured": 0.0,
            "ksi_capture_pct": 0.0,
            "lift_vs_random": float("nan"),
        }
    weights = month_crashes["severity"].map(severity_weights).fillna(1.0)
    in_top = month_crashes["segment_id"].isin(top)
    hit_segments = int(month_crashes.loc[in_top, "segment_id"].nunique())
    captured = int(in_top.sum())
    ksi_total = float(weights.sum())
    ksi_captured = float(weights[in_top].sum())
    capture_share = captured / total
    return {
        "hit_rate": hit_segments / n,
        "hit_segments": hit_segments,
        "crashes_total": total,
        "crashes_captured": captured,
        "crash_capture_pct": 100.0 * capture_share,
        "ksi_total": ksi_total,
        "ksi_captured": ksi_captured,
        "ksi_capture_pct": 100.0 * ksi_captured / ksi_total if ksi_total else 0.0,
        "lift_vs_random": capture_share / random_share if random_share else float("nan"),
    }


def _emerging_analysis(
    top_ids: list[str],
    matched_before: pd.DataFrame,
    month_start: pd.Timestamp,
    month_crashes: pd.DataFrame,
    window_days: int = _EMERGING_WINDOW_DAYS,
) -> dict:
    """Emerging-risk: Top-N'de olup son `window_days` günde SIFIR kazası olan
    segmentler ve bunlardan ay içinde gerçekten kaza alanların sayısı.

    Bu, 'proaktif vs reaktif' kanıtının çekirdeğidir: reaktif hotspot analizi
    bu segmentleri TANIM GEREĞİ göremez (yakın geçmişte kaza kaydı yok).
    """
    window_start = month_start - pd.Timedelta(days=window_days)
    recent = matched_before[matched_before["crash_dt_utc"] >= window_start]
    recent_segments = set(recent["segment_id"])
    emerging = [seg for seg in top_ids if seg not in recent_segments]
    month_segments = set(month_crashes["segment_id"])
    hits = [seg for seg in emerging if seg in month_segments]
    return {
        "emerging_segments": len(emerging),
        "emerging_hits": len(hits),
        "emerging_hit_rate": len(hits) / len(emerging) if emerging else float("nan"),
        "emerging_hit_ids": sorted(hits),
    }


def _representative_days(month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Ayın ortasına en yakın bir hafta içi + bir hafta sonu günü seçer."""
    mid = pd.Timestamp(f"{month}-15")
    weekday: pd.Timestamp | None = None
    weekend: pd.Timestamp | None = None
    for offset in range(7):
        for cand in (mid + pd.Timedelta(days=offset), mid - pd.Timedelta(days=offset)):
            if cand.month != mid.month:
                continue
            if weekday is None and cand.dayofweek < 5:
                weekday = cand
            if weekend is None and cand.dayofweek >= 5:
                weekend = cand
        if weekday is not None and weekend is not None:
            break
    if weekday is None or weekend is None:  # pragma: no cover - 7 günde ikisi de bulunur
        raise RuntimeError(f"Temsilî gün bulunamadı: {month}")
    return weekday, weekend


def _representative_timestamps(month: str) -> list[pd.Timestamp]:
    """Ayın temsilî skorlama zamanları: (hafta içi + hafta sonu) × 4 saat profili.

    Saatler yerel saat (America/Los_Angeles) cinsindendir; UTC'ye çevrilir.
    """
    days = _representative_days(month)
    stamps = []
    for day in days:
        for hour in _REP_HOURS:
            local = pd.Timestamp(
                year=day.year, month=day.month, day=day.day, hour=hour, tz=_LOCAL_TZ
            )
            stamps.append(local.tz_convert("UTC"))
    return stamps


def _jsonable(obj: object) -> object:
    """NaN → None ve numpy skalerlerini saf Python'a çevirir (JSON güvenliği)."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        obj = float(obj)
    if isinstance(obj, float) and math.isnan(obj):
        return None
    return obj


# --------------------------------------------------------------------------- #
# Model tarafı: aylık eğitim + skorlama çerçevesi
# --------------------------------------------------------------------------- #


def _train_month_model(
    train_df: pd.DataFrame, cfg: Config
) -> tuple[CatBoostClassifier, list[str]]:
    """Ay başlangıcından önceki satırlarla hafif CatBoost eğitir (Optuna yok)."""
    features = baseline.feature_columns(train_df)
    x = baseline.prepare_x(train_df, features)
    y = train_df[baseline.TARGET].astype(int)
    model = baseline.train_model(x, y, cfg, _BACKTEST_OVERRIDES)
    return model, list(x.columns)


def _build_score_frame(
    cfg: Config,
    segments: gpd.GeoDataFrame,
    timestamps: list[pd.Timestamp],
    matched_before: pd.DataFrame,
    poi: pd.DataFrame,
    exposure: pd.DataFrame | None,
    wx: pd.DataFrame,
) -> pd.DataFrame:
    """(segment × temsilî saat) skorlama çerçevesini eğitimle AYNI şemayla kurar.

    `predict.RiskService` kullanılmaz; feature'lar doğrudan `build_table._add_*`
    fonksiyonlarıyla üretilir. SIZINTI KURALI: `matched_before` yalnızca ay
    başlangıcından ÖNCEKİ kazaları içermelidir (çağıran filtreler).
    """
    idx = pd.MultiIndex.from_product(
        [segments["segment_id"], timestamps], names=["segment_id", "timestamp_utc"]
    )
    base = idx.to_frame(index=False)
    base["timestamp_utc"] = pd.to_datetime(base["timestamp_utc"], utc=True)
    base = build_table._add_temporal(base, cfg)
    base = build_table._add_weather(base, cfg, wx=wx)
    base = build_table._add_road(base, segments)
    base = build_table._add_historical(base, matched_before)
    base = build_table._add_neighbor_history(base, segments, matched_before)
    base = build_table._add_interactions(base)
    base = _add_poi(base, poi)
    return _add_exposure(base, exposure)


def _model_topn(
    model: CatBoostClassifier,
    features: list[str],
    frame: pd.DataFrame,
    top_n: int,
) -> list[str]:
    """Temsilî saatlerdeki olasılıkların segment ortalaması → en yüksek N segment."""
    from catboost import Pool

    x = baseline.prepare_x(frame, features)
    cat_idx = [i for i, c in enumerate(x.columns) if c in baseline.CAT_FEATURES]
    prob = model.predict_proba(Pool(x, cat_features=cat_idx))[:, 1]
    scored = pd.DataFrame({"segment_id": frame["segment_id"].to_numpy(), "prob": prob})
    seg_mean = scored.groupby("segment_id", as_index=False)["prob"].mean()
    # Eşitlikte segment_id'ye göre sıralama → deterministik liste.
    seg_mean = seg_mean.sort_values(["prob", "segment_id"], ascending=[False, True])
    return seg_mean["segment_id"].head(top_n).tolist()


# --------------------------------------------------------------------------- #
# Agregasyon + rapor
# --------------------------------------------------------------------------- #

_POOLED_KEYS = ("crashes_total", "crashes_captured", "ksi_total", "ksi_captured")


def _aggregate_side(month_metrics: list[dict], top_n: int, n_total: int) -> dict:
    """Ay-ay metrik listesinden bir taraf (model veya hotspot) agregatı üretir.

    Havuzlanmış (pooled) yakalama payları toplam sayımlardan; hit_rate ise ay
    ortalamasından hesaplanır (aylar arası kıyas daha okunur).
    """
    sums = {k: sum(m[k] for m in month_metrics) for k in _POOLED_KEYS}
    capture_share = (
        sums["crashes_captured"] / sums["crashes_total"] if sums["crashes_total"] else 0.0
    )
    ksi_share = sums["ksi_captured"] / sums["ksi_total"] if sums["ksi_total"] else 0.0
    random_share = top_n / n_total if n_total else float("nan")
    return {
        "hit_rate_mean": float(np.mean([m["hit_rate"] for m in month_metrics])),
        "crash_capture_pct_pooled": 100.0 * capture_share,
        "ksi_capture_pct_pooled": 100.0 * ksi_share,
        "lift_vs_random_pooled": capture_share / random_share if random_share else float("nan"),
        **{k: (float(v) if isinstance(v, float) else int(v)) for k, v in sums.items()},
    }


def _aggregate(results: list[dict], top_n: int, n_total: int) -> dict:
    """Tüm ayların agregat kıyası: model vs hotspot + emerging toplamları."""
    agg = {
        "months_evaluated": len(results),
        "top_n": top_n,
        "n_total_segments": n_total,
        "model": _aggregate_side([r["model"] for r in results], top_n, n_total),
        "hotspot": _aggregate_side([r["hotspot"] for r in results], top_n, n_total),
        "overlap_mean": float(np.mean([r["overlap_topn"] for r in results])),
        "model_emerging_segments_total": sum(
            r["model_emerging"]["emerging_segments"] for r in results
        ),
        "model_emerging_hits_total": sum(r["model_emerging"]["emerging_hits"] for r in results),
        "hotspot_emerging_segments_total": sum(
            r["hotspot_emerging"]["emerging_segments"] for r in results
        ),
        "hotspot_emerging_hits_total": sum(
            r["hotspot_emerging"]["emerging_hits"] for r in results
        ),
        # Şans (chance) taban çizgisi: emerging aday sayısı kadar segment RASTGELE
        # seçilseydi beklenen ay-içi isabet — proaktiflik iddiası buna kıyaslanır.
        "model_emerging_expected_hits_random": float(
            sum(
                r["model_emerging"]["emerging_segments"]
                * r["unique_crash_segments"]
                / n_total
                for r in results
            )
        ),
    }
    return agg


def _conclusion_lines(agg: dict) -> list[str]:
    """Agregat sayılardan DÜRÜST sonuç paragrafını üretir (kazanan uydurulmaz)."""
    m, h = agg["model"], agg["hotspot"]
    lines: list[str] = []
    capture_diff = m["crash_capture_pct_pooled"] - h["crash_capture_pct_pooled"]
    ksi_diff = m["ksi_capture_pct_pooled"] - h["ksi_capture_pct_pooled"]

    if capture_diff > 0 and ksi_diff > 0:
        verdict = (
            "Model, hem ham kaza yakalamada hem KSI-ağırlıklı yakalamada klasik "
            "hotspot analizinin ÖNÜNDE."
        )
    elif capture_diff < 0 and ksi_diff < 0:
        verdict = (
            "Model, hem ham kaza yakalamada hem KSI-ağırlıklı yakalamada klasik "
            "hotspot analizinin GERİSİNDE kaldı. Bu sonucu olduğu gibi raporluyoruz."
        )
    else:
        verdict = (
            "Sonuç karışık: model bir metrikte önde, diğerinde geride. "
            "Tek kazanan ilan etmek dürüst olmaz."
        )
    lines.append(
        f"{verdict} Havuzlanmış kaza yakalama: model %{m['crash_capture_pct_pooled']:.2f} "
        f"vs hotspot %{h['crash_capture_pct_pooled']:.2f} "
        f"(fark {capture_diff:+.2f} puan); KSI yakalama: model "
        f"%{m['ksi_capture_pct_pooled']:.2f} vs hotspot %{h['ksi_capture_pct_pooled']:.2f} "
        f"(fark {ksi_diff:+.2f} puan)."
    )
    lines.append(
        f"Her iki yaklaşım da rastgele seçimden çok daha iyi: lift model "
        f"{m['lift_vs_random_pooled']:.1f}×, hotspot {h['lift_vs_random_pooled']:.1f}× "
        f"(Top-{agg['top_n']} / {agg['n_total_segments']} segment)."
    )
    if capture_diff <= 0:
        lines.append(
            "Kök neden analizi: eğitim tablosunun negatif örnekleme tasarımı (bkz. "
            "`build_table` docstring) negatifleri pozitiflerle AYNI segment ve saat "
            "dağılımından örnekler; böylece her segmentin pozitif oranı yaklaşık "
            "1/(1+neg_pos_ratio) olur ve 'hangi segment' sinyali eğitimden BİLİNÇLİ olarak "
            "çıkarılır (tabloda yalnızca geçmişte kaza görmüş segmentler bulunur). Bu tasarım "
            "'ne zaman / hangi koşulda' sorusu için doğrudur; ancak TÜM şehir segmentlerini "
            "sıralamak eğitim dağılımının dışına düşer ve model, geçmiş kaza yoğunluğu en "
            "yüksek segmentleri öne koymaz — hatta düşük kazalı segmentlerde ilk kazanın "
            "`hist=0` satırında gerçekleşmesi nedeniyle tarihsel sayım sinyali hafifçe ters "
            "öğrenilebilir. Ham sayımı doğrudan ölçen reaktif hotspot listesi bu kıyasta "
            "yapısal olarak avantajlıdır; nitekim iki listenin ortalama örtüşmesi yalnızca "
            f"{agg['overlap_mean']:.1f}/{agg['top_n']} segmenttir."
        )
        lines.append(
            "Öneri: belediyeye 'en riskli N segment' listesi satılacaksa, segmentler-arası "
            "sıralamayı hedefleyen ayrı bir eğitim tasarımı (örn. tüm segment-saat uzayından "
            "rastgele negatif örnekleme veya segment-düzeyi beklenen kaza sayısı modeli) "
            "gerekir; mevcut model koşullu ('bu segmentte hangi saat/hava riskli?') soruda "
            "değerlidir. Bu bulgu metrik uydurularak gizlenmemiş, olduğu gibi raporlanmıştır."
        )
    emerging_hits = agg["model_emerging_hits_total"]
    emerging_total = agg["model_emerging_segments_total"]
    expected = agg["model_emerging_expected_hits_random"]
    if emerging_total > 0:
        # Proaktiflik iddiası ancak isabet, şans taban çizgisinin belirgin
        # üzerindeyse yapılır (en az 3 isabet VE beklentinin 2 katı) — uydurma yok.
        if emerging_hits >= 3 and emerging_hits > 2 * expected:
            lines.append(
                f"Proaktif katkı (emerging-risk): model Top-{agg['top_n']} listelerine, son "
                f"365 günde HİÇ kazası olmayan toplam {emerging_total} segment girdi; bunlardan "
                f"{emerging_hits} tanesi ilgili ay içinde gerçekten kaza aldı (rastgele seçim "
                f"beklentisi ~{expected:.1f}). Reaktif hotspot analizi bu segmentleri tanım "
                "gereği listeleyemez (yakın geçmişte kayıt yok); bu ayrışma modelin proaktif "
                "katma değerine işaret eder."
            )
        else:
            lines.append(
                f"Emerging-risk tarafında model Top-{agg['top_n']} listelerine son 365 günde "
                f"kazasız {emerging_total} segment girdi; bunlardan yalnızca {emerging_hits} "
                f"tanesi ay içinde kaza aldı. Aynı sayıda segment RASTGELE seçilseydi beklenen "
                f"isabet ~{expected:.1f} olurdu — sonuç şans seviyesinden ayrışmıyor. "
                "'Proaktif öngörü' iddiası bu veriyle DESTEKLENMEDİ; bunu açıkça belirtiyoruz."
            )
    else:
        lines.append(
            "Model Top-N listeleri tamamen yakın geçmişte kazası olan segmentlerden oluştu "
            "(emerging segment yok): model bu yapılandırmada büyük ölçüde tarihsel sayımı "
            "yeniden üretiyor. Proaktiflik iddiası bu backtest'te kanıtlanamadı."
        )
    lines.append(
        "Sınırlılıklar: 12 aylık pencere ve Top-20 küçük örneklemdir; tek şehir (SF), tek "
        "kaza kaynağı (CCRS). Sonuçlar aralık/parametre seçimine duyarlı olabilir; bu rapor "
        "seçici metrik sunmaz, tüm aylar tabloda ham haliyle verilmiştir."
    )
    return lines


def _write_markdown(results: list[dict], agg: dict, cfg: Config, path: Path) -> None:
    """Türkçe backtest raporunu (yöntem + ay tablosu + agregat + emerging) yazar."""
    m, h = agg["model"], agg["hotspot"]
    lines = [
        "# WP6 — Backtest: Model vs Klasik Hotspot (Rolling-Origin)",
        "",
        f"- Bölge: {cfg.region_name} | Değerlendirme ayları: "
        f"{results[0]['month']} … {results[-1]['month']} ({agg['months_evaluated']} ay)",
        f"- Top-N: {agg['top_n']} | Toplam segment (payda): {agg['n_total_segments']}",
        f"- Şiddet ağırlıkları (KSI): {cfg.severity_weights}",
        "",
        "## Yöntem",
        "",
        "Her ay `M` için:",
        "",
        "1. **Eğitim**: `model_table` içindeki `timestamp_utc < M` satırlarıyla hafif "
        "CatBoost (300 iterasyon, `auto_class_weights=Balanced`, Optuna kapalı) eğitilir.",
        "2. **Model Top-N**: ayın ortasındaki bir hafta içi + bir hafta sonu günü, "
        f"yerel {list(_REP_HOURS)} saatlerinde (toplam 8 temsilî zaman) TÜM segmentler "
        "skorlanır; segment başına olasılık ortalamasının en yüksek N'i alınır. "
        "Tarihsel feature'lara (hist_*, neigh_*) yalnızca `crash_dt_utc < M` kazaları "
        "verilir — ay içi bilgi sızmaz.",
        f"3. **Klasik hotspot Top-N**: `M` öncesi son {_HOTSPOT_LOOKBACK_DAYS} günün "
        "(≈3 yıl) kaza sayımı en yüksek N segmenti (reaktif yaklaşım).",
        "4. **Gerçekleşme**: ay içindeki gerçek kazalar `matched_crashes.parquet`'ten "
        "ölçülür (model_table örneklemeli olduğu için ground truth olarak KULLANILMAZ).",
        f"5. **Emerging-risk**: Top-N'de olup son {_EMERGING_WINDOW_DAYS} günde sıfır "
        "kazası olan segmentler; bunlardan ay içinde kaza alanlar sayılır.",
        "",
        "Metrikler: `hit_rate` (Top-N'de en az 1 kaza alan segment oranı), "
        "`crash_capture_pct` (ay kazalarının yakalanan payı), `ksi_capture_pct` "
        "(şiddet-ağırlıklı pay), `lift_vs_random` (yakalama payı / (N/toplam segment)).",
        "",
        "## Ay-ay sonuçlar",
        "",
        "| Ay | Kaza | Model hit | Hotspot hit | Model yakalama % | Hotspot yakalama % "
        "| Model KSI % | Hotspot KSI % | Model lift | Hotspot lift | Örtüşme | Emerging (hit/aday) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        mm, hh, em = r["model"], r["hotspot"], r["model_emerging"]
        lines.append(
            f"| {r['month']} | {mm['crashes_total']} "
            f"| {mm['hit_rate']:.2f} | {hh['hit_rate']:.2f} "
            f"| {mm['crash_capture_pct']:.2f} | {hh['crash_capture_pct']:.2f} "
            f"| {mm['ksi_capture_pct']:.2f} | {hh['ksi_capture_pct']:.2f} "
            f"| {mm['lift_vs_random']:.1f}× | {hh['lift_vs_random']:.1f}× "
            f"| {r['overlap_topn']}/{agg['top_n']} "
            f"| {em['emerging_hits']}/{em['emerging_segments']} |"
        )
    lines += [
        "",
        "## Agregat kıyas (havuzlanmış)",
        "",
        "| Metrik | Model | Hotspot |",
        "|---|---|---|",
        f"| hit_rate (ay ortalaması) | {m['hit_rate_mean']:.3f} | {h['hit_rate_mean']:.3f} |",
        f"| crash_capture_pct | {m['crash_capture_pct_pooled']:.2f} "
        f"| {h['crash_capture_pct_pooled']:.2f} |",
        f"| ksi_capture_pct | {m['ksi_capture_pct_pooled']:.2f} "
        f"| {h['ksi_capture_pct_pooled']:.2f} |",
        f"| lift_vs_random | {m['lift_vs_random_pooled']:.1f}× "
        f"| {h['lift_vs_random_pooled']:.1f}× |",
        f"| yakalanan kaza (toplam {m['crashes_total']}) | {m['crashes_captured']} "
        f"| {h['crashes_captured']} |",
        f"| yakalanan KSI puanı (toplam {m['ksi_total']:.0f}) | {m['ksi_captured']:.0f} "
        f"| {h['ksi_captured']:.0f} |",
        "",
        "## Emerging-risk analizi (proaktif vs reaktif)",
        "",
        f"- Model Top-N'e giren, son 365 günde kazasız segment (12 ay toplamı): "
        f"**{agg['model_emerging_segments_total']}**",
        f"- Bunlardan ay içinde gerçekten kaza alan (**emerging_hits**): "
        f"**{agg['model_emerging_hits_total']}** (rastgele seçim beklentisi: "
        f"~{agg['model_emerging_expected_hits_random']:.1f})",
        f"- Karşılaştırma için hotspot listelerindeki emerging segment/hit: "
        f"{agg['hotspot_emerging_segments_total']}/{agg['hotspot_emerging_hits_total']} "
        "(hotspot 3 yıllık sayıma dayandığından son 365 günü kazasız segmentler listeye "
        "ancak eski kazalarla girebilir).",
        "",
        "## Dürüst sonuç",
        "",
    ]
    lines += [line + "\n" for line in _conclusion_lines(agg)]
    path.write_text("\n".join(lines), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Ana akış
# --------------------------------------------------------------------------- #


def run_backtest(
    cfg: Config | None = None, months: list[str] | None = None, top_n: int = 20
) -> dict:
    """Rolling-origin backtest'i uçtan uca koşar; JSON + Markdown raporu yazar."""
    import geopandas as gpd

    cfg = cfg or get_config()
    months = months or list(DEFAULT_MONTHS)

    table = baseline.load_table(cfg)
    matched = pd.read_parquet(
        cfg.paths.resolved("interim") / map_match.MATCHED_CRASHES_PARQUET
    )
    segments = gpd.read_parquet(
        cfg.paths.resolved("processed") / map_match.SEGMENTS_PARQUET
    )
    n_total = len(segments)
    poi = load_poi(cfg)
    exposure = load_exposure(cfg)
    wx = weather_mod.fetch_weather(cfg)
    logger.info(
        "Backtest: %d ay, Top-%d, %d segment (payda), %d eşleşmiş kaza, %d tablo satırı",
        len(months), top_n, n_total, len(matched), len(table),
    )

    results: list[dict] = []
    for month in months:
        start, _end = _month_bounds(month)
        train_df = _training_slice(table, start)
        if train_df[baseline.TARGET].nunique() < 2:
            logger.warning("%s atlandı: eğitim diliminde iki sınıf yok.", month)
            continue
        before = _matched_before(matched, start)
        month_crashes = _month_crashes(matched, month)

        model, features = _train_month_model(train_df, cfg)
        frame = _build_score_frame(
            cfg, segments, _representative_timestamps(month), before, poi, exposure, wx
        )
        model_top = _model_topn(model, features, frame, top_n)
        hotspot_top = _hotspot_topn(before, start, top_n)

        result = {
            "month": month,
            "train_rows": int(len(train_df)),
            "unique_crash_segments": int(month_crashes["segment_id"].nunique()),
            "model": _evaluate_topn(model_top, month_crashes, cfg.severity_weights, n_total),
            "hotspot": _evaluate_topn(
                hotspot_top, month_crashes, cfg.severity_weights, n_total
            ),
            "model_emerging": _emerging_analysis(model_top, before, start, month_crashes),
            "hotspot_emerging": _emerging_analysis(hotspot_top, before, start, month_crashes),
            "overlap_topn": len(set(model_top) & set(hotspot_top)),
            "model_top_segments": model_top,
            "hotspot_top_segments": hotspot_top,
        }
        results.append(result)
        logger.info(
            "%s | kaza=%d | model yakalama %%%.1f (hit %.2f) | hotspot yakalama %%%.1f "
            "(hit %.2f) | emerging %d/%d",
            month,
            result["model"]["crashes_total"],
            result["model"]["crash_capture_pct"],
            result["model"]["hit_rate"],
            result["hotspot"]["crash_capture_pct"],
            result["hotspot"]["hit_rate"],
            result["model_emerging"]["emerging_hits"],
            result["model_emerging"]["emerging_segments"],
        )

    if not results:
        raise RuntimeError("Hiçbir ay değerlendirilemedi (eğitim dilimleri yetersiz).")

    agg = _aggregate(results, top_n, n_total)
    payload = {
        "method": {
            "months": [r["month"] for r in results],
            "top_n": top_n,
            "n_total_segments": n_total,
            "representative_hours_local": list(_REP_HOURS),
            "hotspot_lookback_days": _HOTSPOT_LOOKBACK_DAYS,
            "emerging_window_days": _EMERGING_WINDOW_DAYS,
            "catboost_overrides": _BACKTEST_OVERRIDES,
            "severity_weights": cfg.severity_weights,
        },
        "months": results,
        "aggregate": agg,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORTS_DIR / BACKTEST_JSON
    json_path.write_text(
        json.dumps(_jsonable(payload), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    md_path = REPORTS_DIR / BACKTEST_MD
    _write_markdown(results, agg, cfg, md_path)
    logger.info("Rapor yazıldı: %s ve %s", json_path, md_path)
    return payload


def main() -> None:
    """CLI girişi: `python -m roadrisk.models.backtest [--months A:B] [--top-n N]`."""
    parser = argparse.ArgumentParser(
        description="Rolling-origin backtest: model vs klasik hotspot analizi."
    )
    parser.add_argument(
        "--months",
        default=None,
        help="Ay aralığı '2023-01:2023-06' veya liste '2023-01,2023-03' "
        f"(varsayılan: {DEFAULT_MONTHS[0]}:{DEFAULT_MONTHS[-1]})",
    )
    parser.add_argument("--top-n", type=int, default=20, help="Top-N liste boyutu")
    args = parser.parse_args()
    months = _parse_months(args.months) if args.months else None
    run_backtest(months=months, top_n=args.top_n)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    main()
