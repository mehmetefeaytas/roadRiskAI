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


def test_historical_windows_monotonic_and_safe() -> None:
    """Pencereler iç içe (7≤30≤90≤365≤all) ve t'den kesinlikle önce."""
    seg = "A_B_0"
    matched = _matched(
        seg,
        ["2022-06-01", "2022-11-01", "2023-01-15", "2023-02-10", "2023-02-20"],
    )
    rows = pd.DataFrame(
        {"segment_id": [seg], "timestamp_utc": pd.to_datetime(["2023-02-25"], utc=True)}
    )
    out = build_table._add_historical(rows.copy(), matched)
    r = out.iloc[0]
    assert r["hist_crash_7d"] <= r["hist_crash_30d"] <= r["hist_crash_90d"]
    assert r["hist_crash_90d"] <= r["hist_crash_365d"] <= r["hist_crash_count"]
    # 25 Şubat'tan önceki 7 gün (18-25 Şub) → sadece 2023-02-20.
    assert r["hist_crash_7d"] == 1
    assert r["hist_crash_count"] == 5  # hepsi geçmişte


def test_neighbor_history_leakage_safe() -> None:
    """Komşu segmentin kazaları yalnızca t'den önce sayılır."""
    segments = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "B_C_0"],  # B düğümünü paylaşır → komşu
            "u": [1, 2],
            "v": [2, 3],
        }
    )
    # Kazalar komşu segment B_C_0 üzerinde.
    matched = _matched("B_C_0", ["2023-01-10", "2023-02-01", "2023-06-01"])
    rows = pd.DataFrame(
        {"segment_id": ["A_B_0"], "timestamp_utc": pd.to_datetime(["2023-02-15"], utc=True)}
    )
    out = build_table._add_neighbor_history(rows.copy(), segments, matched)
    r = out.iloc[0]
    # 15 Şubat'tan önce komşuda 2 kaza (10 Oca + 1 Şub); Haziran sayılmaz.
    assert r["neigh_crash_count"] == 2
    # Son 30 gün (16 Oca-15 Şub) → sadece 1 Şubat.
    assert r["neigh_crash_30d"] == 1


def test_cyclic_time_in_range() -> None:
    from roadrisk.config import load_config

    df = pd.DataFrame(
        {"timestamp_utc": pd.to_datetime(
            ["2023-03-15T18:00:00Z", "2023-07-04T02:00:00Z"], utc=True)}
    )
    out = build_table._add_temporal(df.copy(), load_config())
    for c in ["hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos"]:
        assert out[c].between(-1.0, 1.0).all()
    assert out["day_of_year"].between(1, 366).all()


def test_positives_dedup_and_count() -> None:
    from roadrisk.config import load_config

    seg = "A_B_0"
    matched = pd.DataFrame(
        {
            "segment_id": [seg, seg, "C_D_0"],
            # İlk ikisi aynı saat → tek pozitif, crash_count=2.
            "crash_dt_utc": pd.to_datetime(
                ["2023-01-01 08:10", "2023-01-01 08:50", "2023-01-01 09:00"], utc=True
            ),
            "severity": ["injury", "pdo", "pdo"],
        }
    )
    pos = build_table._positives(matched, load_config())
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
    all_ids = np.array(["A_B_0", "C_D_0", "E_F_0", "G_H_0", "I_J_0"])
    neg = build_table._sample_negatives(positives, cfg, rng, all_segment_ids=all_ids)
    pos_keys = set(zip(positives["segment_id"], positives["timestamp_utc"], strict=True))
    neg_keys = set(zip(neg["segment_id"], neg["timestamp_utc"], strict=True))
    assert pos_keys.isdisjoint(neg_keys)  # negatif asla pozitifle çakışmaz
    assert (neg["crash_occurred"] == 0).all()
    assert len(neg) == 9  # 3 * neg_pos_ratio(3)
    if cfg.neg_sampling == "random":
        # random modda negatifler pozitif-dışı segmentlere de gidebilir.
        assert set(neg["segment_id"]) <= set(all_ids)


def test_negative_sampling_segment_matched_modu() -> None:
    from roadrisk.config import load_config

    cfg = load_config().model_copy(
        update={"neg_pos_ratio": 3.0, "neg_sampling": "segment_matched"}
    )
    positives = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "C_D_0"],
            "timestamp_utc": pd.to_datetime(
                ["2022-06-01 08:00", "2022-06-02 17:00"], utc=True
            ),
            "crash_count": [1, 1],
            "crash_occurred": [1, 1],
        }
    )
    neg = build_table._sample_negatives(positives, cfg, np.random.default_rng(0))
    # Eşlenmiş mod: negatif segmentleri pozitif segment kümesinden gelir.
    assert set(neg["segment_id"]) <= set(positives["segment_id"])
    # Saat-of-day dağılımı pozitiflerinkiyle sınırlı (8 veya 17).
    hours = pd.DatetimeIndex(neg["timestamp_utc"]).hour
    assert set(hours) <= {8, 17}


def test_neighbor_history_hizli_yol_esitligi() -> None:
    """Tek-t (matvec) yolu ile genel (genişletme) yol BİREBİR aynı sonucu vermeli."""
    segs = pd.DataFrame(
        {
            "segment_id": ["a", "b", "c", "d"],
            # a-b-c bir düğümü paylaşır (1); c-d başka düğümü (2).
            "u": [1, 1, 1, 2],
            "v": [10, 11, 2, 12],
        }
    )
    t = pd.Timestamp("2022-06-01 10:00", tz="UTC")
    matched = pd.DataFrame(
        {
            "segment_id": ["b", "b", "c", "d"],
            "crash_dt_utc": [
                t - pd.Timedelta(days=3),
                t - pd.Timedelta(days=45),
                t - pd.Timedelta(days=1),
                t - pd.Timedelta(days=10),
            ],
        }
    )
    # 150+ satır → hızlı yol tetiklenir (aynı t, len>100).
    rows = pd.DataFrame(
        {"segment_id": ["a", "b", "c", "d"] * 40,
         "timestamp_utc": [t] * 160}
    )
    fast = build_table._add_neighbor_history(rows.copy(), segs, matched)
    # Genel yolu zorla: iki farklı t ver, sonra yalnız t satırlarını karşılaştır.
    rows2 = rows.copy()
    rows2 = pd.concat(
        [rows2, pd.DataFrame({"segment_id": ["a"],
                              "timestamp_utc": [t + pd.Timedelta(hours=1)]})],
        ignore_index=True,
    )
    slow = build_table._add_neighbor_history(rows2, segs, matched).iloc[:160]
    assert fast["neigh_crash_count"].tolist() == slow["neigh_crash_count"].tolist()
    assert fast["neigh_crash_30d"].tolist() == slow["neigh_crash_30d"].tolist()
    # Aritmetik sağlama: a'nın komşuları b,c → all=3+1=4? b'nin 2 + c'nin 1 = 3+...
    by = fast.iloc[:4].set_index("segment_id")
    assert by.loc["a", "neigh_crash_count"] == 3  # b(2) + c(1)
    assert by.loc["a", "neigh_crash_30d"] == 2    # b(1, 3g) + c(1, 1g)
    assert by.loc["d", "neigh_crash_count"] == 1  # yalnız c
