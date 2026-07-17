"""SHAP faktör ailesi → aday karşı-önlem eşlemesi — KURAL TABANLI.

DÜRÜSTLÜK (kritik): Bu modüldeki öneriler MODEL ÇIKTISI DEĞİLDİR. SHAP'ın
işaret ettiği baskın faktör ailesine, yol güvenliği pratiğinden derlenmiş
sabit bir kural tablosuyla eşlenirler. Her öneri `source: "rule_based"`
etiketi taşır ve UI'da "Önerilen önlem (kural tabanlı, model çıktısı değil)"
diye gösterilir. Karar destek aracıdır; mühendislik etüdünün yerine geçmez.
"""

from __future__ import annotations

#: Öznitelik → faktör ailesi. explain.FEATURE_LABELS ile aynı ad uzayı.
FACTOR_FAMILIES: dict[str, str] = {
    "is_dark": "lighting",
    "lit": "lighting",
    "hour_sin": "time_pattern",
    "hour_cos": "time_pattern",
    "hour": "time_pattern",
    "dow_sin": "time_pattern",
    "dow_cos": "time_pattern",
    "is_weekend": "time_pattern",
    "is_holiday": "time_pattern",
    "maxspeed_kph": "speed",
    "highway": "speed",
    "lanes": "speed",
    "precipitation": "weather",
    "rain": "weather",
    "snowfall": "weather",
    "wind_speed_10m": "weather",
    "weather_code": "weather",
    "temperature_2m": "weather",
    "precip_x_dark": "weather",
    "precip_x_speed": "weather",
    "junction_degree": "junction",
    "has_signal": "junction",
    "sinuosity": "geometry",
    "oneway": "geometry",
    "length_m": "geometry",
    "hist_crash_count": "history",
    "hist_crash_7d": "history",
    "hist_crash_30d": "history",
    "hist_crash_90d": "history",
    "hist_crash_365d": "history",
    "neigh_crash_count": "history",
    "neigh_crash_30d": "history",
    "n_nightlife_250m": "nightlife",
    "dist_school_m": "school",
    "est_hourly_volume": "volume",
    "day_of_year": "time_pattern",
    "month_sin": "time_pattern",
    "month_cos": "time_pattern",
    "day_of_week": "time_pattern",
}

#: Faktör ailesi → aday önlemler (Türkçe; kural tabanlı, model çıktısı DEĞİL).
RULES: dict[str, dict[str, str]] = {
    "lighting": {
        "title": "Aydınlatma denetimi",
        "action": "Sokak aydınlatması etüdü; eksik/arızalı armatür tespiti, "
        "retro-reflektif şerit ve işaretleme yenileme.",
    },
    "speed": {
        "title": "Hız yönetimi",
        "action": "Hız denetimi (mobil radar), trafik sakinleştirme "
        "(kasis/daraltma) ve hız limiti uygunluk incelemesi.",
    },
    "weather": {
        "title": "Yağış/zemin önlemi",
        "action": "Drenaj ve kayma direnci (sürtünme) muayenesi; hava tetikli "
        "değişken mesaj işareti (VMS) uyarısı değerlendirmesi.",
    },
    "junction": {
        "title": "Kavşak güvenliği",
        "action": "Sinyal zamanlaması gözden geçirme, korumalı dönüş fazı ve "
        "görüş üçgeni/işaretleme iyileştirmesi.",
    },
    "geometry": {
        "title": "Geometri iyileştirmesi",
        "action": "Viraj işaretleme/uyarı levhaları, şerit düzeni ve banket "
        "güvenliği etüdü.",
    },
    "history": {
        "title": "Kronik nokta etüdü",
        "action": "Tekrarlayan kaza örüntüsü için detaylı saha etüdü ve "
        "çarpışma diyagramı analizi (yüksek geçmiş yoğunluk).",
    },
    "nightlife": {
        "title": "Gece hayatı önlemi",
        "action": "Gece saatlerinde hedefli denetim, yaya geçidi aydınlatması "
        "ve taksi/toplu taşıma erişimi iyileştirmesi.",
    },
    "school": {
        "title": "Okul bölgesi güvenliği",
        "action": "Okul bölgesi hız uygulaması, geçit görevlisi ve yaya "
        "altyapısı (bariyer/geçit) kontrolü.",
    },
    "volume": {
        "title": "Yoğunluk yönetimi",
        "action": "Zirve saat trafik yönetimi; şerit/sinyal kapasite "
        "değerlendirmesi (yüksek maruziyet).",
    },
    "time_pattern": {
        "title": "Zamana bağlı denetim",
        "action": "Riskin yoğunlaştığı saat/günlerde hedefli devriye ve "
        "denetim planlaması.",
    },
}


def suggest(factors: list[dict], max_suggestions: int = 3) -> list[dict]:
    """SHAP faktör listesinden aday önlemler üretir (kural tabanlı, etiketli).

    Args:
        factors: `explain` çıktısındaki faktör sözlükleri (en az `feature` ve
            `contribution_pct` alanları; yalnız `direction == "artırıcı"`
            olanlar dikkate alınır — riski AZALTAN faktöre önlem önerilmez).
        max_suggestions: En fazla öneri sayısı.

    Returns:
        Her biri `{family, title, action, trigger_feature, source: "rule_based"}`
        olan liste; katkı yüzdesi sırasına göre, aile başına tek öneri.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for f in factors:
        if f.get("direction") == "azaltıcı":
            continue
        family = FACTOR_FAMILIES.get(f.get("feature", ""))
        if family is None or family in seen:
            continue
        # "Kronik nokta etüdü" yalnız GERÇEKTEN geçmiş kaza varsa anlamlı;
        # sıfır-geçmişli (emerging) segmentte bu öneri yanıltıcı olur.
        if family == "history" and not (f.get("value") or 0):
            continue
        rule = RULES[family]
        out.append(
            {
                "family": family,
                "title": rule["title"],
                "action": rule["action"],
                "trigger_feature": f["feature"],
                "trigger_pct": f.get("contribution_pct"),
                "source": "rule_based",  # DÜRÜSTLÜK: model çıktısı değil
            }
        )
        seen.add(family)
        if len(out) >= max_suggestions:
            break
    return out
