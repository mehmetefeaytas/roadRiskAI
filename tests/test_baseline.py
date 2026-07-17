"""Faz 3: baseline model saf fonksiyon testleri (risk skoru eşleme, metrikler)."""

from __future__ import annotations

import numpy as np

from roadrisk.models import baseline


def test_risk_score_maps_0_100_and_monotonic() -> None:
    # Basit ayrılabilir kalibrasyon: p arttıkça risk artmalı.
    p_fit = np.array([0.0, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0])
    y_fit = np.array([0, 0, 0, 0, 1, 1, 1])
    cal = baseline.RiskCalibrator.fit(p_fit, y_fit)

    scores = cal.risk_score(np.array([0.0, 0.5, 1.0]))
    assert scores.min() >= 0 and scores.max() <= 100
    # Monotonik olmayan azalma yok.
    assert scores[0] <= scores[1] <= scores[2]


def test_risk_score_clipped() -> None:
    cal = baseline.RiskCalibrator.fit(
        np.array([0.0, 1.0]), np.array([0, 1])
    )
    s = cal.risk_score(np.array([-0.5, 1.5]))  # aralık dışı → clip
    assert s[0] == 0.0
    assert s[1] == 100.0


def test_calibrator_json_roundtrip() -> None:
    cal = baseline.RiskCalibrator.fit(
        np.array([0.0, 0.3, 0.7, 1.0]), np.array([0, 0, 1, 1])
    )
    restored = baseline.RiskCalibrator.from_json(cal.to_json())
    p = np.array([0.2, 0.5, 0.9])
    assert np.allclose(cal.calibrate(p), restored.calibrate(p))


def test_evaluate_perfect_separation() -> None:
    y = np.array([0, 0, 0, 1, 1, 1])
    p = np.array([0.1, 0.2, 0.3, 0.7, 0.8, 0.9])
    m = baseline.evaluate(y, p)
    assert m["pr_auc"] > 0.99
    assert m["roc_auc"] > 0.99
    assert 0.0 <= m["brier"] <= 1.0


def test_feature_columns_excludes_leakage() -> None:
    import pandas as pd

    df = pd.DataFrame(
        {
            "crash_occurred": [0, 1],
            "crash_count": [0, 1],
            "segment_id": ["a", "b"],
            "timestamp_utc": pd.to_datetime(["2022-01-01", "2022-01-02"], utc=True),
            "seg_lat": [37.7, 37.8],
            "seg_lon": [-122.4, -122.5],
            "hour": [3, 4],
            "precipitation": [0.0, 1.0],
        }
    )
    feats = baseline.feature_columns(df)
    for banned in ["crash_occurred", "crash_count", "segment_id", "timestamp_utc",
                   "seg_lat", "seg_lon"]:
        assert banned not in feats
    assert "hour" in feats and "precipitation" in feats
