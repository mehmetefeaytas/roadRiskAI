"""Faz 5: SHAP tabanlı açıklanabilirlik — risk skorunun insan-okunur sürücüleri.

Her (segment, zaman) için modelin ürettiği risk skorunu, o tahmine en çok katkı
yapan özniteliklere ayrıştırır. SHAP değerleri CatBoost'un NATIVE yöntemiyle
(`get_feature_importance(..., type="ShapValues")`) hesaplanır; `shap` kütüphanesi
kategorik öznitelikle (highway, weather_code) sorun çıkardığı için kullanılmaz.

Açıklamalar GERÇEK SHAP değerlerinden gelir — hiçbir katkı/yön elle gömülü değildir.
Faz 6 API'si demo bölgesini `explain_batch` ile tek Pool'da ön-hesaplayıp hızlı sunar.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from catboost import Pool

from roadrisk.models import baseline

if TYPE_CHECKING:
    from roadrisk.models.predict import RiskService

logger = logging.getLogger(__name__)

# Özellik -> kısa Türkçe etiket (summary ve factor.label için).
FEATURE_LABELS: dict[str, str] = {
    "hour": "saat",
    "day_of_week": "haftanın günü",
    "is_weekend": "hafta sonu",
    "is_dark": "karanlık/gece",
    "is_holiday": "resmi tatil",
    "precipitation": "yağış",
    "rain": "yağmur",
    "snowfall": "kar",
    "temperature_2m": "sıcaklık",
    "wind_speed_10m": "rüzgâr",
    "weather_code": "hava durumu",
    "highway": "yol tipi",
    "length_m": "segment uzunluğu",
    "lanes": "şerit sayısı",
    "maxspeed_kph": "hız limiti",
    "sinuosity": "virajlılık",
    "junction_degree": "kavşak karmaşıklığı",
    "oneway": "tek yön",
    "hist_crash_count": "geçmiş toplam kaza",
    "hist_crash_7d": "son 7 günde kaza",
    "hist_crash_30d": "son 30 günde kaza",
    "hist_crash_90d": "son 90 günde kaza",
    "hist_crash_365d": "son 1 yılda kaza",
    "neigh_crash_count": "komşu segment geçmiş kaza",
    "neigh_crash_30d": "komşu segment son 30 gün",
    "hour_sin": "saat (döngüsel)",
    "hour_cos": "saat (döngüsel)",
    "dow_sin": "gün (döngüsel)",
    "dow_cos": "gün (döngüsel)",
    "month_sin": "ay (döngüsel)",
    "month_cos": "ay (döngüsel)",
    "day_of_year": "yılın günü",
    "precip_x_dark": "yağış × karanlık",
    "precip_x_speed": "yağış × hız",
    "dist_school_m": "okula mesafe",
    "n_nightlife_250m": "gece hayatı yoğunluğu (250 m)",
    "has_signal": "sinyalizasyon",
    "lit": "yol aydınlatması",
    "est_hourly_volume": "tahmini trafik hacmi",
}

_GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def _f(v: Any, ndigits: int = 1) -> float:
    """Ham (numpy/py) değeri yuvarlanmış float'a çevirir."""
    return round(float(v), ndigits)


# Özellik -> (ham değer) alıp anlamlı Türkçe değer-ifadesi üreten formatter.
# is_dark/is_weekend/oneway/is_holiday 0/1 → anlamlı sözcük; kategorikler olduğu gibi.
_FORMATTERS: dict[str, Callable[[Any], str]] = {
    "hour": lambda v: f"saat {int(v):02d}:00",
    "day_of_week": lambda v: _GUNLER[int(v) % 7],
    "is_weekend": lambda v: "hafta sonu" if int(v) else "hafta içi",
    "is_dark": lambda v: "karanlık/gece" if int(v) else "gündüz",
    "is_holiday": lambda v: "resmi tatil" if int(v) else "tatil değil",
    "precipitation": lambda v: f"{_f(v)} mm yağış",
    "rain": lambda v: f"{_f(v)} mm yağmur",
    "snowfall": lambda v: f"{_f(v)} cm kar",
    "temperature_2m": lambda v: f"{_f(v)}°C sıcaklık",
    "wind_speed_10m": lambda v: f"{_f(v)} km/s rüzgâr",
    "weather_code": lambda v: f"hava kodu {v}",
    "highway": lambda v: f"{v} yol",
    "length_m": lambda v: f"{int(round(float(v)))} m uzunluk",
    "lanes": lambda v: f"{int(round(float(v)))} şerit",
    "maxspeed_kph": lambda v: f"{int(round(float(v)))} km/s hız limiti",
    "sinuosity": lambda v: f"virajlılık {_f(v, 2)}",
    "junction_degree": lambda v: f"{int(v)} bağlantılı kavşak",
    "oneway": lambda v: "tek yön" if int(v) else "çift yön",
    "hist_crash_count": lambda v: f"geçmişte {int(v)} kaza",
    "hist_crash_30d": lambda v: f"son 30 günde {int(v)} kaza",
    "dist_school_m": lambda v: f"okula {int(round(float(v)))} m",
    "n_nightlife_250m": lambda v: f"250 m'de {int(v)} gece mekânı",
    "has_signal": lambda v: "sinyalizasyonlu" if int(v) else "sinyalsiz",
    "lit": lambda v: {"yes": "aydınlatmalı yol", "no": "aydınlatmasız yol"}.get(
        str(v), "aydınlatma bilinmiyor"
    ),
    "est_hourly_volume": lambda v: f"~{int(round(float(v)))} araç/saat (tahmini)",
}


def _cat_feature_idx(svc: RiskService) -> list[int]:
    """Eğitim kolon sırasındaki kategorik öznitelik indeksleri."""
    return [i for i, c in enumerate(svc.features) if c in baseline.CAT_FEATURES]


def _raw_value(v: Any) -> Any:
    """Ham öznitelik değerini JSON-uyumlu Python tipine çevirir (NaN → None)."""
    if v is None:
        return None
    if isinstance(v, float | np.floating):
        f = float(v)
        return None if np.isnan(f) else f
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


# Ham değeri kullanıcıya göstermenin anlamsız olduğu türetilmiş öznitelikler
# (döngüsel kodlama, etkileşim çarpımları) → yalnızca etiket gösterilir.
_LABEL_ONLY = {
    "hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos",
    "precip_x_dark", "precip_x_speed",
}


def _value_expr(feature: str, value: Any) -> str:
    """Özellik için değer-ifadesi (değer yoksa yalnızca etiket)."""
    label = FEATURE_LABELS.get(feature, feature)
    if value is None:
        return f"{label} bilinmiyor"
    if feature in _LABEL_ONLY:
        return label
    fmt = _FORMATTERS.get(feature)
    if fmt is None:
        # Ham sayıysa okunur biçimde yuvarla.
        if isinstance(value, float):
            return f"{label} {value:.1f}"
        return f"{label} {value}"
    try:
        return fmt(value)
    except (TypeError, ValueError):
        return f"{label} {value}"


def _factors_from_shap(
    svc: RiskService,
    shap_row: np.ndarray,
    x_row: pd.Series,
    top_k: int,
) -> list[dict]:
    """Tek satırın SHAP vektöründen top_k insan-okunur faktör üretir.

    `shap_row` uzunluğu n_özellik (base value HARİÇ). En büyük |shap| olan top_k
    özellik seçilir; contribution_pct bu top_k'nin |shap|'ı içinde 100'e normalize
    edilir. direction SHAP işaretinden gelir (pozitif → riski artırıcı).
    """
    abs_vals = np.abs(shap_row)
    order = np.argsort(-abs_vals)[:top_k]
    denom = float(abs_vals[order].sum()) or 1.0

    factors: list[dict] = []
    for i in order:
        feature = svc.features[i]
        shap = float(shap_row[i])
        value = _raw_value(x_row.iloc[i])
        pct = round(100.0 * abs(shap) / denom, 1)
        direction = "artırıcı" if shap > 0 else "azaltıcı"
        expr = _value_expr(feature, value)
        yön_fiil = "artırıyor" if shap > 0 else "azaltıyor"
        factors.append(
            {
                "feature": feature,
                "label": FEATURE_LABELS.get(feature, feature),
                "value": value,
                "shap": round(shap, 4),
                "contribution_pct": pct,
                "direction": direction,
                "text": f"%{pct:g} {expr} (riski {yön_fiil})",
            }
        )
    return factors


def _summary(risk_score: int, factors: list[dict]) -> str:
    """İnsan-okunur tek satırlık özet: '%84 risk: %40 yağış, %30 karanlık, ...'."""
    parts = [f"%{f['contribution_pct']:g} {f['label']}" for f in factors]
    return f"%{risk_score} risk: " + ", ".join(parts)


def explain_batch(
    svc: RiskService,
    segment_ids: list[str],
    t: pd.Timestamp,
    top_k: int = 3,
) -> dict[str, dict]:
    """Segment listesi için t anındaki açıklamaları TEK Pool ile toplu hesaplar.

    Tüm segmentlerin özellik çerçevesi tek seferde kurulur; olasılık, risk skoru ve
    SHAP değerleri tek `Pool` üzerinden hesaplanır (API ön-hesaplama performansı).
    Dönüş: {segment_id: explain-dict} (bkz. `explain`).
    """
    frame = svc._feature_frame(segment_ids, t)
    x = baseline.prepare_x(frame, svc.features)
    cat_idx = _cat_feature_idx(svc)
    pool = Pool(x, cat_features=cat_idx)

    prob = svc.model.predict_proba(pool)[:, 1]
    risk = svc.calibrator.risk_score(prob).astype(int)
    shap_values = svc.model.get_feature_importance(pool, type="ShapValues")
    # Son sütun base value; öznitelik katkıları için düşürülür.
    shap_features = shap_values[:, :-1]

    out: dict[str, dict] = {}
    seg_col = frame["segment_id"].to_numpy()
    for row in range(len(frame)):
        factors = _factors_from_shap(svc, shap_features[row], x.iloc[row], top_k)
        score = int(risk[row])
        out[str(seg_col[row])] = {
            "segment_id": str(seg_col[row]),
            "risk_score": score,
            "prob": float(prob[row]),
            "factors": factors,
            "summary": _summary(score, factors),
        }
    return out


def explain(
    svc: RiskService,
    segment_id: str,
    t: pd.Timestamp,
    top_k: int = 3,
) -> dict:
    """Bir (segment, zaman) için risk skoru + top_k insan-okunur risk sürücüsü.

    Dönüş sözlüğü::

        {
          "segment_id": str, "risk_score": int, "prob": float,
          "factors": [
             {"feature": str, "label": str, "value": <ham değer>,
              "shap": float, "contribution_pct": float,
              "direction": "artırıcı" | "azaltıcı", "text": str}
          ],
          "summary": str,
        }

    `factors` yalnızca EN BÜYÜK |shap|'a sahip top_k özelliktir ve |shap|'a göre
    azalan sıralıdır. `contribution_pct` bu top_k faktörün |shap| değerleri içinde
    100'e normalize edilir. `direction` SHAP işaretinden gelir. Tüm açıklamalar
    gerçek SHAP değerlerinden üretilir — elle gömülü değildir.
    """
    return explain_batch(svc, [segment_id], t, top_k)[segment_id]


if __name__ == "__main__":
    from roadrisk.models.predict import RiskService as _RiskService

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    svc = _RiskService.load()
    ts = pd.Timestamp("2023-02-15 18:00", tz="UTC")  # kış akşamı (yoğun saat)
    scored = svc.score_all(ts)
    top_segment = scored.nlargest(1, "risk_score")["segment_id"].iloc[0]
    result = explain(svc, str(top_segment), ts, top_k=3)

    logger.info("En riskli segment: %s @ %s", top_segment, ts)
    logger.info("Özet: %s", result["summary"])
    for f in result["factors"]:
        logger.info(
            "  - %s | shap=%+.4f | katkı=%%%.1f | %s",
            f["label"], f["shap"], f["contribution_pct"], f["text"],
        )
