"""Faz 2: feature engineering testleri — özellikle SIZINTI (leakage) güvenliği."""

from __future__ import annotations

import numpy as np
import pandas as pd

from roadrisk.features import build_table, map_match


def test_segment_id_format() -> None:
    assert map_match.segment_id(1, 2, 0) == "1_2_0"


def _matched(seg: str, times: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "segment_id": seg,
            "crash_dt_utc": pd.to_datetime(times, utc=True),
        }
    )


def test_historical_is_leakage_safe() -> None:
    """t anındaki satır, YALNIZCA t'den kesinlikle önceki kazaları saymalı."""
    seg = "A_B_0"
    matched = _matched(seg, ["2023-01-01 00:00", "2023-02-01 00:00", "2023-03-01 00:00"])
    rows = pd.DataFrame(
        {
            "segment_id": [seg, seg, seg, seg],
            "timestamp_utc": pd.to_datetime(
                [
                    "2022-12-31 23:00",  # tüm kazalardan önce → 0
                    "2023-02-01 00:00",  # t = ikinci kaza anı → sadece 1. sayılır (kendisi hariç)
                    "2023-03-15 00:00",  # üç kazadan sonra → 3
                    "2023-02-15 00:00",  # ilk iki kazadan sonra → 2
                ],
                utc=True,
            ),
        }
    )
    out = build_table._add_historical(rows.copy(), matched)
    assert list(out["hist_crash_count"]) == [0, 1, 3, 2]
    # Gelecekteki/aynı-an kaza asla sayılmaz.
    assert out["hist_crash_count"].iloc[1] == 1


def test_historical_30d_window() -> None:
    seg = "A_B_0"
    matched = _matched(seg, ["2023-01-01", "2023-01-20", "2023-02-25"])
    rows = pd.DataFrame(
        {
            "segment_id": [seg],
            "timestamp_utc": pd.to_datetime(["2023-02-01"], utc=True),
        }
    )
    out = build_table._add_historical(rows.copy(), matched)
    # 2023-02-01'den önceki 30 gün: 2023-01-02..2023-02-01 → sadece 2023-01-20.
    assert out["hist_crash_30d"].iloc[0] == 1
    assert out["hist_crash_count"].iloc[0] == 2


def test_positives_dedup_and_count() -> None:
    seg = "A_B_0"
    matched = pd.DataFrame(
        {
            "segment_id": [seg, seg, "C_D_0"],
            # İlk ikisi aynı saat → tek pozitif, crash_count=2.
            "crash_dt_utc": pd.to_datetime(
                ["2023-01-01 08:10", "2023-01-01 08:50", "2023-01-01 09:00"], utc=True
            ),
        }
    )
    pos = build_table._positives(matched)
    assert len(pos) == 2
    two = pos[pos["segment_id"] == seg].iloc[0]
    assert two["crash_count"] == 2
    assert (pos["crash_occurred"] == 1).all()


def test_negative_sampling_no_overlap_and_ratio() -> None:
    from roadrisk.config import load_config

    cfg = load_config().model_copy(update={"neg_pos_ratio": 3.0})
    positives = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "C_D_0", "E_F_0"],
            "timestamp_utc": pd.to_datetime(
                ["2022-06-01 08:00", "2022-06-02 17:00", "2022-06-03 22:00"], utc=True
            ),
            "crash_count": [1, 1, 1],
            "crash_occurred": [1, 1, 1],
        }
    )
    rng = np.random.default_rng(0)
    neg = build_table._sample_negatives(positives, cfg, rng)
    pos_keys = set(zip(positives["segment_id"], positives["timestamp_utc"], strict=True))
    neg_keys = set(zip(neg["segment_id"], neg["timestamp_utc"], strict=True))
    assert pos_keys.isdisjoint(neg_keys)  # negatif asla pozitifle çakışmaz
    assert (neg["crash_occurred"] == 0).all()
    assert len(neg) == 9  # 3 * neg_pos_ratio(3)
