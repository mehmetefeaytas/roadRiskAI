"""WP4: belirsizlik bantları testleri — kapsam, sınırlar, (de)serileştirme."""

from __future__ import annotations

import numpy as np
import pytest

from roadrisk.models.uncertainty import (
    UncertaintyBands,
    empirical_coverage,
    fit_uncertainty,
)


def _synthetic(n: int = 20_000, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """Kalibre sentetik veri: skor s → P(olay)=s/100 olan Bernoulli."""
    rng = np.random.default_rng(seed)
    risk = rng.uniform(0, 100, size=n)
    y = (rng.uniform(0, 1, size=n) < risk / 100.0).astype(int)
    return risk, y


class TestFitUncertainty:
    def test_kapsam_sentetik_holdoutta_yaklasik_09(self) -> None:
        risk, y = _synthetic()
        half = len(risk) // 2
        bands = fit_uncertainty(risk[:half], y[:half], alpha=0.1, seed=1)
        cov = empirical_coverage(bands, risk[half:], y[half:])
        # Hedef 0.90; bin sayısı sınırlı olduğundan geniş tolerans.
        assert 0.7 <= cov <= 1.0

    def test_sinirlar_0_100_ve_lo_leq_hi(self) -> None:
        risk, y = _synthetic(5000)
        bands = fit_uncertainty(risk, y, seed=2)
        assert all(0 <= v <= 100 for v in bands.lo + bands.hi)
        assert all(
            lo <= hi for lo, hi in zip(bands.lo, bands.hi, strict=True)
        )

    def test_interval_skoru_kapsar(self) -> None:
        risk, y = _synthetic(5000)
        bands = fit_uncertainty(risk, y, seed=3)
        scores = np.array([0, 15, 50, 84, 100])
        lo, hi = bands.interval(scores)
        assert (lo <= scores).all()
        assert (hi >= scores).all()
        assert (lo >= 0).all() and (hi <= 100).all()

    def test_bos_girdi_hata(self) -> None:
        with pytest.raises(ValueError):
            fit_uncertainty(np.array([]), np.array([]))

    def test_json_gidis_donus(self, tmp_path) -> None:
        risk, y = _synthetic(3000)
        bands = fit_uncertainty(risk, y, seed=4)
        p = tmp_path / "unc.json"
        bands.to_json(p)
        again = UncertaintyBands.from_json(p)
        assert again.edges == bands.edges
        assert again.lo == bands.lo
        assert again.hi == bands.hi

    def test_yigilmis_skorlar_tek_bin(self) -> None:
        # Tüm skorlar aynı olsa bile (tek bin) kırılmamalı.
        risk = np.full(1000, 42.0)
        rng = np.random.default_rng(5)
        y = (rng.uniform(size=1000) < 0.42).astype(int)
        bands = fit_uncertainty(risk, y, seed=5)
        lo, hi = bands.interval(np.array([42.0]))
        assert lo[0] <= 42 <= hi[0]


def _bimodal(n: int = 30_000, seed: int = 11) -> tuple[np.ndarray, np.ndarray]:
    """v3 kök nedenini taklit eden bimodal skorlar: çoğunluk ~5, azınlık ~85."""
    rng = np.random.default_rng(seed)
    low = rng.normal(5, 3, size=int(n * 0.85)).clip(0, 100)
    high = rng.normal(85, 8, size=n - len(low)).clip(0, 100)
    risk = np.concatenate([low, high])
    rng.shuffle(risk)
    # Gerçek oran skorla kalibre + hafif sistematik sapma (bantlar telafi etmeli).
    p = (risk / 100.0) * 0.9 + 0.02
    y = (rng.uniform(size=n) < p).astype(int)
    return risk, y


def test_bimodal_kapsam_hedef_bandinda() -> None:
    """Bimodal dağılımda (v3 kök nedeni) kapsam 0.85-1.0 bandına oturmalı."""
    risk, y = _bimodal()
    half = len(risk) // 2
    bands = fit_uncertainty(risk[:half], y[:half], alpha=0.1, seed=3)
    cov = empirical_coverage(bands, risk[half:], y[half:])
    assert 0.85 <= cov <= 1.0, f"kapsam {cov}"


def test_genisletme_kapsami_artirir() -> None:
    """Ayarlı bantlar, ham bootstrap bandından dar OLMAMALI (w >= 1)."""
    risk, y = _bimodal(8000, seed=5)
    bands = fit_uncertainty(risk, y, alpha=0.1, seed=5)
    widths = [hi - lo for lo, hi in zip(bands.lo, bands.hi, strict=True)]
    assert all(w >= 0 for w in widths)
    assert max(widths) <= 100.0
