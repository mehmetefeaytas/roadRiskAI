"""WP6: backtest saf fonksiyon testleri (ağsız, sentetik veri).

Kapsam: Top-N metrik aritmetiği (hit_rate / capture / lift), KSI ağırlıklı
yakalama, emerging tanımı (365 gün temiz + ay içinde kaza) ve sızıntı
kuralları (ay `M` kazası ne eğitim setine ne tarihsel feature girdisine girer).
"""

from __future__ import annotations

import pandas as pd

from roadrisk.models import backtest

SEV_W = {"fatal": 10.0, "injury": 5.0, "pdo": 1.0}


def _crashes(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    """(segment_id, crash_dt, severity) üçlülerinden sentetik kaza çerçevesi."""
    return pd.DataFrame(
        {
            "segment_id": [r[0] for r in rows],
            "crash_dt_utc": pd.to_datetime([r[1] for r in rows], utc=True),
            "severity": [r[2] for r in rows],
        }
    )


# --------------------------------------------------------------------------- #
# Ay ayrıştırma
# --------------------------------------------------------------------------- #


def test_parse_months_range_and_list() -> None:
    assert backtest._parse_months("2023-01:2023-03") == ["2023-01", "2023-02", "2023-03"]
    assert backtest._parse_months("2023-01,2023-06") == ["2023-01", "2023-06"]


def test_month_bounds_utc() -> None:
    start, end = backtest._month_bounds("2023-02")
    assert start == pd.Timestamp("2023-02-01", tz="UTC")
    assert end == pd.Timestamp("2023-03-01", tz="UTC")


# --------------------------------------------------------------------------- #
# Top-N metrik aritmetiği
# --------------------------------------------------------------------------- #


def test_evaluate_topn_known_arithmetic() -> None:
    # 4 segmentlik liste, 100 segmentlik evren, 5 kaza: a(2), b(1) yakalanır.
    top = ["a", "b", "c", "d"]
    month = _crashes(
        [
            ("a", "2023-01-05", "fatal"),
            ("a", "2023-01-10", "pdo"),
            ("b", "2023-01-15", "injury"),
            ("x", "2023-01-20", "pdo"),
            ("y", "2023-01-25", "injury"),
        ]
    )
    m = backtest._evaluate_topn(top, month, SEV_W, n_total_segments=100)
    # hit_rate: a ve b kaza aldı → 2/4.
    assert m["hit_rate"] == 0.5
    assert m["hit_segments"] == 2
    # capture: 3/5 kaza Top-N'de.
    assert m["crashes_captured"] == 3
    assert m["crash_capture_pct"] == 60.0
    # KSI: yakalanan 10+1+5=16, toplam 10+1+5+1+5=22.
    assert m["ksi_captured"] == 16.0
    assert m["ksi_total"] == 22.0
    assert abs(m["ksi_capture_pct"] - 100.0 * 16.0 / 22.0) < 1e-9
    # lift: 0.6 / (4/100) = 15.
    assert abs(m["lift_vs_random"] - 15.0) < 1e-9


def test_evaluate_topn_empty_month() -> None:
    m = backtest._evaluate_topn(["a"], _crashes([]), SEV_W, n_total_segments=10)
    assert m["hit_rate"] == 0.0
    assert m["crash_capture_pct"] == 0.0
    assert m["ksi_capture_pct"] == 0.0
    # Kaza yokken lift tanımsızdır — uydurulmaz.
    assert m["lift_vs_random"] != m["lift_vs_random"]  # NaN


def test_evaluate_topn_unknown_severity_weight_defaults_to_one() -> None:
    month = _crashes([("a", "2023-01-05", "bilinmeyen")])
    m = backtest._evaluate_topn(["a"], month, SEV_W, n_total_segments=10)
    assert m["ksi_total"] == 1.0
    assert m["ksi_capture_pct"] == 100.0


# --------------------------------------------------------------------------- #
# Klasik hotspot
# --------------------------------------------------------------------------- #


def test_hotspot_topn_counts_and_lookback() -> None:
    start = pd.Timestamp("2023-01-01", tz="UTC")
    matched = _crashes(
        [
            ("a", "2022-06-01", "pdo"),
            ("a", "2022-07-01", "pdo"),
            ("b", "2022-08-01", "pdo"),
            # 3 yıllık pencerenin DIŞINDA — sayılmamalı.
            ("c", "2019-06-01", "pdo"),
            ("c", "2019-07-01", "pdo"),
            ("c", "2019-08-01", "pdo"),
        ]
    )
    before = backtest._matched_before(matched, start)
    top = backtest._hotspot_topn(before, start, top_n=2)
    assert top == ["a", "b"]


def test_hotspot_topn_deterministic_tie_break() -> None:
    start = pd.Timestamp("2023-01-01", tz="UTC")
    matched = _crashes([("z", "2022-06-01", "pdo"), ("a", "2022-06-02", "pdo")])
    # Eşit sayımda segment_id sırası belirleyici olmalı.
    assert backtest._hotspot_topn(matched, start, top_n=2) == ["a", "z"]


# --------------------------------------------------------------------------- #
# Emerging-risk tanımı
# --------------------------------------------------------------------------- #


def test_emerging_definition_clean_365d_and_hit_in_month() -> None:
    start = pd.Timestamp("2023-01-01", tz="UTC")
    matched_before = _crashes(
        [
            ("recent", "2022-11-01", "pdo"),  # son 365 günde kaza var → emerging DEĞİL
            ("old", "2021-06-01", "pdo"),  # kazası 365 günden eski → emerging
        ]
    )
    month = _crashes([("old", "2023-01-10", "injury"), ("recent", "2023-01-11", "pdo")])
    top = ["recent", "old", "never"]  # 'never' hiç kaza görmemiş → emerging
    em = backtest._emerging_analysis(top, matched_before, start, month)
    assert em["emerging_segments"] == 2  # old + never
    assert em["emerging_hits"] == 1  # yalnız old ay içinde kaza aldı
    assert em["emerging_hit_ids"] == ["old"]
    assert em["emerging_hit_rate"] == 0.5


def test_emerging_empty_when_all_recent() -> None:
    start = pd.Timestamp("2023-01-01", tz="UTC")
    matched_before = _crashes([("a", "2022-12-15", "pdo")])
    em = backtest._emerging_analysis(["a"], matched_before, start, _crashes([]))
    assert em["emerging_segments"] == 0
    assert em["emerging_hits"] == 0
    assert em["emerging_hit_rate"] != em["emerging_hit_rate"]  # NaN


# --------------------------------------------------------------------------- #
# Sızıntı kuralları
# --------------------------------------------------------------------------- #


def test_training_slice_excludes_month_rows() -> None:
    start, _ = backtest._month_bounds("2023-01")
    table = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                ["2022-12-31 23:00", "2023-01-01 00:00", "2023-01-15 12:00"], utc=True
            ),
            "crash_occurred": [1, 1, 0],
        }
    )
    train = backtest._training_slice(table, start)
    # Ay başlangıcı ve sonrası eğitime GİRMEZ (sınır dahil değil).
    assert len(train) == 1
    assert train["timestamp_utc"].max() < start


def test_matched_before_excludes_month_crashes() -> None:
    start, _ = backtest._month_bounds("2023-01")
    matched = _crashes(
        [("a", "2022-12-30", "pdo"), ("a", "2023-01-02", "pdo"), ("a", "2023-01-20", "pdo")]
    )
    before = backtest._matched_before(matched, start)
    assert len(before) == 1
    assert (before["crash_dt_utc"] < start).all()


def test_historical_features_do_not_leak_month_crash() -> None:
    """Ay `M` içindeki kaza, `M` içindeki skorlama zamanının hist_* girdisine girmez."""
    from roadrisk.features import build_table

    start, _ = backtest._month_bounds("2023-01")
    matched = _crashes(
        [
            ("s1", "2022-12-01", "pdo"),  # ay öncesi → sayılır
            ("s1", "2023-01-05", "pdo"),  # ay içi → SIZMAMALI
        ]
    )
    frame = pd.DataFrame(
        {
            "segment_id": ["s1"],
            "timestamp_utc": pd.to_datetime(["2023-01-15 18:00"], utc=True),
        }
    )
    leaky = build_table._add_historical(frame.copy(), matched)
    safe = build_table._add_historical(frame.copy(), backtest._matched_before(matched, start))
    # Filtresiz girdi ay içi kazayı sayardı; sızıntı kuralı bunu engeller.
    assert int(leaky["hist_crash_365d"].iloc[0]) == 2
    assert int(safe["hist_crash_365d"].iloc[0]) == 1
    assert int(safe["hist_crash_count"].iloc[0]) == 1


# --------------------------------------------------------------------------- #
# Temsilî zamanlar
# --------------------------------------------------------------------------- #


def test_representative_timestamps_profile() -> None:
    stamps = backtest._representative_timestamps("2023-03")
    assert len(stamps) == 8  # 2 gün × 4 saat
    local = pd.DatetimeIndex(stamps).tz_convert(backtest._LOCAL_TZ)
    assert set(local.hour) == set(backtest._REP_HOURS)
    assert all(ts.month == 3 for ts in local)
    # Bir hafta içi + bir hafta sonu günü.
    dows = {d for d in local.dayofweek}
    assert any(d < 5 for d in dows)
    assert any(d >= 5 for d in dows)


# --------------------------------------------------------------------------- #
# Agregasyon
# --------------------------------------------------------------------------- #


def test_aggregate_side_pools_counts() -> None:
    months = [
        {
            "hit_rate": 0.5,
            "crashes_total": 10,
            "crashes_captured": 4,
            "ksi_total": 20.0,
            "ksi_captured": 10.0,
        },
        {
            "hit_rate": 0.25,
            "crashes_total": 10,
            "crashes_captured": 2,
            "ksi_total": 30.0,
            "ksi_captured": 5.0,
        },
    ]
    agg = backtest._aggregate_side(months, top_n=5, n_total=100)
    assert agg["hit_rate_mean"] == 0.375
    assert agg["crash_capture_pct_pooled"] == 30.0  # 6/20
    assert agg["ksi_capture_pct_pooled"] == 30.0  # 15/50
    assert abs(agg["lift_vs_random_pooled"] - (0.3 / 0.05)) < 1e-9
    assert agg["crashes_captured"] == 6


def test_aggregate_emerging_chance_baseline() -> None:
    """Emerging şans taban çizgisi: aday × (ay kaza segmenti / toplam segment)."""
    side = {
        "hit_rate": 0.0,
        "crashes_total": 1,
        "crashes_captured": 0,
        "ksi_total": 1.0,
        "ksi_captured": 0.0,
    }
    results = [
        {
            "model": dict(side),
            "hotspot": dict(side),
            "overlap_topn": 0,
            "unique_crash_segments": 50,
            "model_emerging": {"emerging_segments": 10, "emerging_hits": 1},
            "hotspot_emerging": {"emerging_segments": 0, "emerging_hits": 0},
        }
    ]
    agg = backtest._aggregate(results, top_n=20, n_total=1000)
    # 10 aday × (50/1000) = 0.5 beklenen isabet.
    assert abs(agg["model_emerging_expected_hits_random"] - 0.5) < 1e-9
    assert agg["model_emerging_hits_total"] == 1


def test_jsonable_replaces_nan() -> None:
    payload = backtest._jsonable({"a": float("nan"), "b": [1.0, float("nan")], "c": 2})
    assert payload["a"] is None
    assert payload["b"][1] is None
    assert payload["c"] == 2
