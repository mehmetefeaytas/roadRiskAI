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


def fit_uncertainty(
    risk_cal: np.ndarray,
    y_cal: np.ndarray,
    n_bins: int = 10,
    alpha: float = 0.1,
    n_boot: int = 500,
    seed: int = 42,
) -> UncertaintyBands:
    """Kalibrasyon kümesinden skor-binli belirsizlik bantları üretir.

    Args:
        risk_cal: Kalibrasyon satırlarının 0-100 risk skorları.
        y_cal: Aynı satırların ikili gerçek etiketi (0/1).
        n_bins: Skor bin sayısı (kantil kenarlı; boş bin oluşmaz).
        alpha: 1-alpha hedef kapsam (0.1 → %90).
        n_boot: Bin başına bootstrap örnekleme sayısı.
        seed: Belirlenimcilik için tohum.

    Returns:
        `UncertaintyBands` — her bin için gözlenen pozitif oranın
        (bootstrap alpha/2, 1-alpha/2 kantilleri) × 100 bandı.
    """
    risk_cal = np.asarray(risk_cal, dtype=float)
    y_cal = np.asarray(y_cal, dtype=float)
    if len(risk_cal) != len(y_cal) or len(risk_cal) == 0:
        raise ValueError("risk_cal ve y_cal aynı uzunlukta ve boş olmamalı.")

    rng = np.random.default_rng(seed)
    # Kantil kenarlar: her binde yeterli örnek olsun; uçlar 0/100'e sabitlenir.
    qs = np.linspace(0, 1, n_bins + 1)
    edges = np.quantile(risk_cal, qs)
    edges[0], edges[-1] = 0.0, 100.0
    edges = np.unique(edges)  # yığılmış skorlarda tekrar eden kenarları birleştir

    lo: list[float] = []
    hi: list[float] = []
    for i in range(len(edges) - 1):
        left, right = edges[i], edges[i + 1]
        mask = (
            (risk_cal >= left) & (risk_cal < right)
            if i < len(edges) - 2
            else (risk_cal >= left) & (risk_cal <= right)
        )
        ys = y_cal[mask]
        if len(ys) == 0:  # pragma: no cover - kantil kenarlarla oluşmaz
            lo.append(left)
            hi.append(right)
            continue
        boots = rng.choice(ys, size=(n_boot, len(ys)), replace=True).mean(axis=1)
        lo.append(float(np.quantile(boots, alpha / 2) * 100.0))
        hi.append(float(np.quantile(boots, 1 - alpha / 2) * 100.0))

    return UncertaintyBands(
        edges=[float(e) for e in edges], lo=lo, hi=hi,
        alpha=alpha, n_cal=int(len(y_cal)),
    )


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
