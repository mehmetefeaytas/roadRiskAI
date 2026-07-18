"""Risk skoru belirsizlik bantları — skor-binli split kalibrasyon aralıkları.

Her servis edilen risk skoru bir `[lo, hi]` aralığıyla döner: "bu skor
bandındaki segment-saatlerin GERÇEK olay oranı, kalibrasyon verisine göre
yüksek olasılıkla bu aralıktadır".

Yöntem (DÜRÜSTLÜK notu):
    Klasik satır-başı split-conformal, İKİLİ (0/1) hedefte dejenere-geniş
    aralıklar üretir: konformite skoru |y − p| olduğunda nadir-olay
    rejiminde üst kantil ~(1−p) olur ve aralık [~0, ~100]'e şişer — doğru ama
    bilgisizdir. Bu yüzden burada MONDRIAN (skor-binli) split yaklaşım
    kullanılır: kalibrasyon kümesi skor onluklarına bölünür; her bin için
    gözlenen pozitif oranın bootstrap kantil aralığı hesaplanır ve o bindeki
    her skora aynı bant atanır. Kapsam, eğitime girmemiş zamansal holdout
    üzerinde ampirik olarak test edilir (~%90 hedef) ve README'de raporlanır.
    Bu bir "hangi skoru üreteceğim" aralığı değil, "skorun işaret ettiği
    gerçek oran" aralığıdır — UI'da öyle etiketlenir.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

UNCERTAINTY_JSON = "uncertainty.json"


@dataclass
class UncertaintyBands:
    """Skor-binli belirsizlik bantları: bin kenarları (0-100) + lo/hi skorlar."""

    edges: list[float]  # uzunluk n_bins+1, 0..100
    lo: list[float]     # bin başına alt skor (0-100)
    hi: list[float]     # bin başına üst skor (0-100)
    alpha: float
    n_cal: int

    def interval(self, risk_scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Her skor için (lo, hi) bandı döner (0-100 tam sayı)."""
        scores = np.asarray(risk_scores, dtype=float)
        idx = np.clip(
            np.searchsorted(self.edges, scores, side="right") - 1,
            0, len(self.lo) - 1,
        )
        lo = np.array(self.lo)[idx]
        hi = np.array(self.hi)[idx]
        # Bant, skorun kendisini de kapsasın (bin-içi tekdüzelik garantisi).
        return (
            np.minimum(lo, scores).round().astype(int),
            np.maximum(hi, scores).round().astype(int),
        )

    def to_json(self, path: Path) -> None:
        path.write_text(json.dumps(self.__dict__, indent=2))
        logger.info("Belirsizlik bantları yazıldı: %s", path)

    @classmethod
    def from_json(cls, path: Path) -> UncertaintyBands:
        return cls(**json.loads(path.read_text()))


def _merged_fixed_edges(risk: np.ndarray, n_bins: int, min_n: int) -> np.ndarray:
    """Sabit-genişlik [0,100] kenarları; az-örnekli binler komşusuyla birleşir.

    Kantil kenarlar bimodal skor dağılımında çöküyordu (v3 kök nedeni);
    sabit ızgara + birleştirme her binde ≥ min_n örnek garanti eder.
    """
    edges = list(np.linspace(0.0, 100.0, n_bins + 1))
    while len(edges) > 2:
        counts = [
            int(((risk >= edges[i]) & (risk < edges[i + 1])).sum())
            if i < len(edges) - 2
            else int(((risk >= edges[i]) & (risk <= edges[i + 1])).sum())
            for i in range(len(edges) - 1)
        ]
        small = [i for i, c in enumerate(counts) if c < min_n]
        if not small:
            break
        i = small[0]
        # Az-örnekli bini daha küçük komşusuyla birleştir (kenarı sil).
        drop = i + 1 if i == 0 or (
            i < len(counts) - 1 and counts[i + 1] <= counts[i - 1]
        ) else i
        edges.pop(drop)
    return np.array(edges)


def fit_uncertainty(
    risk_cal: np.ndarray,
    y_cal: np.ndarray,
    n_bins: int = 10,
    alpha: float = 0.1,
    n_boot: int = 500,
    seed: int = 42,
    min_bin_n: int = 50,
) -> UncertaintyBands:
    """Skor-binli belirsizlik bantları — 2 aşamalı (fit + genişletme ayarı).

    Girdi kendi içinde ikiye bölünür (60/40, karıştırılmış):
      1. FIT: sabit-genişlik + birleştirilmiş binlerde gözlenen pozitif oranın
         bootstrap kantil bandı.
      2. AYAR: bant yarı-genişliği tek skaler `w` ile, ayar diliminde bin-düzeyi
         kapsam hedefi (1-alpha) tutturulana dek şişirilir (ikili arama).
    Nihai ampirik kapsam, ÇAĞIRANIN hiç dokunulmamış üçüncü dilimde
    `empirical_coverage` ile ölçmesi beklenir (dürüstlük — bkz. baseline).
    """
    risk_cal = np.asarray(risk_cal, dtype=float)
    y_cal = np.asarray(y_cal, dtype=float)
    if len(risk_cal) != len(y_cal) or len(risk_cal) == 0:
        raise ValueError("risk_cal ve y_cal aynı uzunlukta ve boş olmamalı.")

    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(risk_cal))
    n_fit = max(1, int(len(perm) * 0.6))
    fit_i, tune_i = perm[:n_fit], perm[n_fit:]
    r_fit, y_fit = risk_cal[fit_i], y_cal[fit_i]
    r_tune, y_tune = risk_cal[tune_i], y_cal[tune_i]
    if len(r_tune) == 0:  # çok küçük girdi: ayar dilimi = fit dilimi
        r_tune, y_tune = r_fit, y_fit

    edges = _merged_fixed_edges(r_fit, n_bins, min_bin_n)

    centers: list[float] = []
    half: list[float] = []
    for i in range(len(edges) - 1):
        left, right = edges[i], edges[i + 1]
        mask = (
            (r_fit >= left) & (r_fit < right)
            if i < len(edges) - 2
            else (r_fit >= left) & (r_fit <= right)
        )
        ys = y_fit[mask]
        if len(ys) == 0:
            centers.append(float((left + right) / 2))
            half.append(float((right - left) / 2))
            continue
        boots = rng.choice(ys, size=(n_boot, len(ys)), replace=True).mean(axis=1)
        lo_b = float(np.quantile(boots, alpha / 2) * 100.0)
        hi_b = float(np.quantile(boots, 1 - alpha / 2) * 100.0)
        centers.append((lo_b + hi_b) / 2)
        half.append(max((hi_b - lo_b) / 2, 0.5))

    def bands_with(w: float) -> UncertaintyBands:
        return UncertaintyBands(
            edges=[float(e) for e in edges],
            lo=[max(0.0, c - w * hw) for c, hw in zip(centers, half, strict=True)],
            hi=[min(100.0, c + w * hw) for c, hw in zip(centers, half, strict=True)],
            alpha=alpha, n_cal=int(len(y_cal)),
        )

    # Genişletme faktörü: ayar diliminde TÜM (dolu) binleri kapsayan en küçük w.
    # Değerlendirme diliminin kendi örnekleme gürültüsü için üstüne %30 pay
    # eklenir — bin sayısı az olduğunda tek kıl-payı kaçırma kapsamı 1/n_bin
    # düşürür; pay bunu emer (bantlar biraz geniş ama DÜRÜST kalır).
    w_lo, w_hi = 1.0, 1.0
    while w_hi < 64.0:
        cov = empirical_coverage(bands_with(w_hi), r_tune, y_tune, min_bin_n=10)
        if np.isnan(cov) or cov >= 1.0:
            break
        w_lo = w_hi
        w_hi *= 2.0
    for _ in range(24):  # ikili arama
        w_mid = (w_lo + w_hi) / 2
        cov = empirical_coverage(bands_with(w_mid), r_tune, y_tune, min_bin_n=10)
        if not np.isnan(cov) and cov >= 1.0:
            w_hi = w_mid
        else:
            w_lo = w_mid
    return bands_with(w_hi * 1.3)


def empirical_coverage(
    bands: UncertaintyBands, risk: np.ndarray, y: np.ndarray, min_bin_n: int = 30
) -> float:
    """Holdout üzerinde bin-düzeyi ampirik kapsam.

    Her (yeterince dolu) bin için holdout pozitif oranı × 100 hesaplanır ve
    bandın içinde kalıp kalmadığına bakılır. Dönen değer: kapsanan bin oranı.
    """
    risk = np.asarray(risk, dtype=float)
    y = np.asarray(y, dtype=float)
    edges = np.array(bands.edges)
    idx = np.clip(np.searchsorted(edges, risk, side="right") - 1, 0, len(bands.lo) - 1)
    covered, total = 0, 0
    for b in range(len(bands.lo)):
        ys = y[idx == b]
        if len(ys) < min_bin_n:
            continue
        rate = float(ys.mean() * 100.0)
        total += 1
        if bands.lo[b] <= rate <= bands.hi[b]:
            covered += 1
    return covered / total if total else float("nan")
