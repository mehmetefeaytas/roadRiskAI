"""Faz 5: SHAP açıklanabilirlik testleri (gerçek modelle, ağ YOK).

Testler yerel parquet + eğitilmiş model (`models/catboost_risk.cbm`) kullanır;
harici ağ çağrısı yapılmaz. Model/tablo yoksa test atlanır.
"""

from __future__ import annotations

import pandas as pd
import pytest

from roadrisk.models import baseline, explain
from roadrisk.models.predict import RiskService

_TS = pd.Timestamp("2023-02-15 18:00", tz="UTC")


@pytest.fixture(scope="module")
def svc() -> RiskService:
    try:
        return RiskService.load()
    except FileNotFoundError as exc:  # model veya tablo hazır değil
        pytest.skip(f"Model/veri hazır değil: {exc}")


@pytest.fixture(scope="module")
def top_segment(svc: RiskService) -> str:
    scored = svc.score_all(_TS)
    return str(scored.nlargest(1, "risk_score")["segment_id"].iloc[0])


def test_explain_returns_exactly_top_k(svc: RiskService, top_segment: str) -> None:
    for k in (1, 3, 5):
        res = explain.explain(svc, top_segment, _TS, top_k=k)
        assert len(res["factors"]) == k


def test_contribution_pct_sums_to_100(svc: RiskService, top_segment: str) -> None:
    res = explain.explain(svc, top_segment, _TS, top_k=3)
    total = sum(f["contribution_pct"] for f in res["factors"])
    assert total == pytest.approx(100.0, abs=0.5)


def test_factors_sorted_by_abs_shap_desc(svc: RiskService, top_segment: str) -> None:
    res = explain.explain(svc, top_segment, _TS, top_k=5)
    abs_shaps = [abs(f["shap"]) for f in res["factors"]]
    assert abs_shaps == sorted(abs_shaps, reverse=True)


def test_deterministic(svc: RiskService, top_segment: str) -> None:
    a = explain.explain(svc, top_segment, _TS, top_k=3)
    b = explain.explain(svc, top_segment, _TS, top_k=3)
    assert a == b


def test_result_schema(svc: RiskService, top_segment: str) -> None:
    res = explain.explain(svc, top_segment, _TS, top_k=3)
    assert res["segment_id"] == top_segment
    assert isinstance(res["risk_score"], int)
    assert 0 <= res["risk_score"] <= 100
    assert 0.0 <= res["prob"] <= 1.0
    assert isinstance(res["summary"], str) and res["summary"]
    for f in res["factors"]:
        assert set(f) == {
            "feature", "label", "value", "shap",
            "contribution_pct", "direction", "text",
        }
        assert f["feature"] in svc.features
        assert f["direction"] in ("artırıcı", "azaltıcı")
        assert isinstance(f["text"], str) and f["text"]


def test_direction_matches_shap_sign(svc: RiskService, top_segment: str) -> None:
    res = explain.explain(svc, top_segment, _TS, top_k=5)
    for f in res["factors"]:
        expected = "artırıcı" if f["shap"] > 0 else "azaltıcı"
        assert f["direction"] == expected


def test_explain_batch_matches_single(svc: RiskService, top_segment: str) -> None:
    segs = svc.segments["segment_id"].astype(str).tolist()[:5]
    if top_segment not in segs:
        segs.append(top_segment)
    batch = explain.explain_batch(svc, segs, _TS, top_k=3)
    assert set(batch) == set(segs)
    single = explain.explain(svc, top_segment, _TS, top_k=3)
    assert batch[top_segment] == single


def test_feature_labels_cover_all_features(svc: RiskService) -> None:
    for feat in svc.features:
        assert feat in explain.FEATURE_LABELS


def test_categorical_features_have_formatters() -> None:
    for feat in baseline.CAT_FEATURES:
        assert feat in explain._FORMATTERS
