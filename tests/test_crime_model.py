"""WP3: suç tahmin modeli testleri — sızıntı güvenliği + örnekleme aritmetiği."""

from __future__ import annotations

import numpy as np
import pandas as pd

from roadrisk.config import load_config
from roadrisk.models import crime_model


def _events(seg: str, times: list[str]) -> pd.DataFrame:
    """Sentetik snap edilmiş olay tablosu (segment_id + incident_dt_utc)."""
    return pd.DataFrame(
        {
            "segment_id": seg,
            "incident_dt_utc": pd.to_datetime(times, utc=True),
        }
    )


def test_crime_history_is_leakage_safe() -> None:
    """hist_crime_* yalnız t'den KESİNLİKLE önceki olayları saymalı."""
    seg = "A_B_0"
    events = _events(
        seg, ["2023-01-01 00:00", "2023-02-01 00:00", "2023-03-01 00:00"]
    )
    rows = pd.DataFrame(
        {
            "segment_id": [seg, seg, seg, seg],
            "timestamp_utc": pd.to_datetime(
                [
                    "2022-12-31 23:00",  # tüm olaylardan önce → 0
                    "2023-02-01 00:00",  # t = ikinci olay ANI → yalnız 1. sayılır
                    "2023-03-15 00:00",  # üç olaydan sonra → 3
                    "2023-02-15 00:00",  # ilk iki olaydan sonra → 2
                ],
                utc=True,
            ),
        }
    )
    out = crime_model._add_crime_history(rows.copy(), events)
    assert list(out["hist_crime_count"]) == [0, 1, 3, 2]
    # t anındaki olay ASLA sayılmaz (satır 1), gelecekteki olay da sayılmaz (satır 0).
    assert out["hist_crime_count"].iloc[1] == 1


def test_crime_history_windows() -> None:
    """Pencereler yarı-açık [t-w, t) ve iç içe (7<=30<=90<=365<=all) olmalı."""
    seg = "A_B_0"
    events = _events(
        seg, ["2022-01-10", "2022-11-01", "2023-01-20", "2023-02-20", "2023-02-24"]
    )
    rows = pd.DataFrame(
        {"segment_id": [seg], "timestamp_utc": pd.to_datetime(["2023-02-25"], utc=True)}
    )
    out = crime_model._add_crime_history(rows.copy(), events)
    r = out.iloc[0]
    # 25 Şubat'tan önceki 7 gün (18-25 Şub) → 20 ve 24 Şubat.
    assert r["hist_crime_7d"] == 2
    # Son 30 gün (26 Oca-25 Şub) → yalnız Şubat olayları (20 Ocak dışarıda).
    assert r["hist_crime_30d"] == 2
    assert r["hist_crime_90d"] == 3  # + 20 Ocak
    assert r["hist_crime_365d"] == 4  # + 1 Kasım 2022 (10 Oca 2022 dışarıda)
    assert r["hist_crime_count"] == 5  # tüm geçmiş
    assert (
        r["hist_crime_7d"]
        <= r["hist_crime_30d"]
        <= r["hist_crime_90d"]
        <= r["hist_crime_365d"]
        <= r["hist_crime_count"]
    )


def test_neighbor_crime_leakage_safe() -> None:
    """Komşu segmentin olayları da yalnız t'den önce sayılmalı."""
    segments = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "B_C_0"],  # B düğümünü paylaşır → komşu
            "u": [1, 2],
            "v": [2, 3],
        }
    )
    events = _events("B_C_0", ["2023-01-25", "2023-02-01", "2023-06-01"])
    rows = pd.DataFrame(
        {"segment_id": ["A_B_0"], "timestamp_utc": pd.to_datetime(["2023-02-15"], utc=True)}
    )
    out = crime_model._add_neighbor_crime(rows.copy(), segments, events)
    # Son 30 gün (16 Oca-15 Şub) → 25 Oca + 1 Şub; Haziran (gelecek) sayılmaz.
    assert out["neigh_crime_30d"].iloc[0] == 2


def test_positives_arithmetic() -> None:
    """Aynı (segment, saat) içindeki çoklu olay TEK pozitif satır olmalı."""
    snapped = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "A_B_0", "C_D_0"],
            # İlk ikisi aynı saat dilimi → tek pozitif, crime_count=2.
            "incident_dt_utc": pd.to_datetime(
                ["2023-01-01 08:10", "2023-01-01 08:50", "2023-01-01 09:00"], utc=True
            ),
        }
    )
    pos = crime_model._positives(snapped)
    assert len(pos) == 2
    two = pos[pos["segment_id"] == "A_B_0"].iloc[0]
    assert two["crime_count"] == 2
    assert two["timestamp_utc"] == pd.Timestamp("2023-01-01 08:00", tz="UTC")
    assert (pos["crime_occurred"] == 1).all()


def test_negative_sampling_ratio_and_disjoint() -> None:
    """Negatif sayısı ~cfg.neg_pos_ratio × pozitif; pozitiflerle çakışmaz."""
    cfg = load_config().model_copy(update={"neg_pos_ratio": 3.0})
    positives = pd.DataFrame(
        {
            "segment_id": ["A_B_0", "C_D_0", "E_F_0"],
            "timestamp_utc": pd.to_datetime(
                ["2022-06-01 08:00", "2022-06-02 17:00", "2022-06-03 22:00"], utc=True
            ),
            "crime_count": [1, 1, 1],
            "crime_occurred": [1, 1, 1],
        }
    )
    rng = np.random.default_rng(0)
    neg = crime_model._sample_negatives(positives, cfg, rng)
    assert len(neg) == 9  # 3 pozitif × oran 3
    assert (neg["crime_occurred"] == 0).all()
    assert set(neg.columns) >= {"segment_id", "timestamp_utc", "crime_occurred"}
    pos_keys = set(zip(positives["segment_id"], positives["timestamp_utc"], strict=True))
    neg_keys = set(zip(neg["segment_id"], neg["timestamp_utc"], strict=True))
    assert pos_keys.isdisjoint(neg_keys)


def test_crime_model_service_meta_beyani() -> None:
    """Servis modu meta'sı yöntemini dürüstçe beyan etmeli."""
    from roadrisk.models.crime_model import CrimeModelService

    svc = CrimeModelService.__new__(CrimeModelService)
    meta = CrimeModelService.meta(svc)
    assert meta["method"] == "catboost_model"
    assert "model" in meta["label_tr"].lower() or "tahmin" in meta["label_tr"].lower()
