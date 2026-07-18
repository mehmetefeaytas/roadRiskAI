---
title: product/interventions.py — kural tabanlı karşı-önlem eşlemesi
category: source
tags: [product, kural-tabanli, shap, karsi-onlem, durustluk, rule-based]
source: raw/code/product-interventions.py
date: 2026-07-18
status: active
---

# product/interventions.py — kural tabanlı karşı-önlem eşlemesi

## TL;DR

SHAP'ın işaret ettiği baskın **faktör ailesini** aday karşı-önlemlere eşleyen **KURAL
TABANLI** modül. Kritik dürüstlük notu: bu önerilerin hiçbiri **MODEL ÇIKTISI DEĞİLDİR** —
yol güvenliği pratiğinden derlenmiş sabit bir kural tablosuyla (`FACTOR_FAMILIES` →
`RULES`) üretilir. Her öneri `source: "rule_based"` etiketi taşır ve UI'da "Önerilen
önlem (kural tabanlı, model çıktısı değil)" diye gösterilir. Karar destek aracıdır;
mühendislik etüdünün yerine geçmez.

## Ana sorumluluklar

- **Öznitelik → aile eşleme:** `FACTOR_FAMILIES` her modeli özniteliğini bir faktör
  ailesine bağlar (`is_dark`→lighting, `maxspeed_kph`→speed, `precipitation`→weather,
  `junction_degree`→junction, `hist_crash_*`→history, `n_nightlife_250m`→nightlife,
  `dist_school_m`→school, `est_hourly_volume`→volume, zaman öznitelikleri→time_pattern,
  geometri→geometry). `explain.FEATURE_LABELS` ile aynı ad uzayı.
- **Aile → önlem tablosu:** `RULES` her aile için `{title, action}` (Türkçe) sabit öneri
  taşır (10 aile: lighting, speed, weather, junction, geometry, history, nightlife,
  school, volume, time_pattern).
- **Öneri üretimi:** `suggest(factors, max_suggestions=3)` SHAP faktör listesinden aile
  başına tek, katkı yüzdesi sırasına göre öneri üretir.

## Tasarım ve kararlar

- **Model çıktısı DEĞİL — mutlak dürüstlük:** Docstring bunu büyük harfle vurgular. Her
  öneri `source: "rule_based"` etiketiyle döner. Bkz. [[concepts/deterministik-fallback]].
- **Yalnız artırıcı faktöre önlem:** `direction == "azaltıcı"` faktörler atlanır — riski
  AZALTAN bir faktöre önlem önermek anlamsız olur.
- **"Kronik nokta" sıfır-geçmişte atlanır:** `family == "history"` önerisi yalnız gerçekten
  geçmiş kaza varsa (`f.get("value")` truthy) verilir; sıfır-geçmişli (emerging) segmentte
  bu öneri yanıltıcı olacağından atlanır. Bu, [[concepts/emerging-risk]] ile tutarlıdır.
- **Aile başına tek öneri:** `seen` seti aynı aileden ikinci öneriyi engeller; en yüksek
  katkılı faktör aileyi temsil eder.
- **`max_suggestions` sınırı:** Varsayılan 3 öneriye ulaşınca döngü durur.

## Öne çıkan entity'ler

- `FACTOR_FAMILIES: dict[str, str]` — öznitelik → faktör ailesi sözlüğü.
- `RULES: dict[str, dict[str, str]]` — aile → `{title, action}` sabit tablosu.
- `suggest(factors, max_suggestions=3)` — öneri listesi; her öğe
  `{family, title, action, trigger_feature, trigger_pct, source: "rule_based"}`.

## Gotcha / dikkat

- **`source: "rule_based"` daima taşınır:** Bu etiket UI'da kaldırılmamalı; öneriyi model
  çıktısı gibi sunmak dürüstlük sözleşmesini ihlal eder.
- **Bilinmeyen öznitelik sessizce atlanır:** `FACTOR_FAMILIES.get(...)` `None` dönerse
  faktör önerisiz geçer — yeni model özniteliği eklenince eşlemeye de eklenmeli.
- **`history` özel durumu `value` alanına bağlı:** Faktör sözlüğünde `value` yoksa/0 ise
  kronik nokta önerisi düşer; explain çıktısının `value` taşıması gerekir.
- **Aile filtresi katkı sırasına duyarlı:** `factors` en yüksek katkıdan sıralı gelmeli
  (explain öyle üretir); aksi hâlde temsil eden faktör değişir.

## Kaynaklar

- [[sources/code/product-interventions]] — bu sayfanın kaynağı (`raw/code/product-interventions.py`).

## İlgili

- [[sources/code/models-explain]] · [[sources/code/product-priority]]
- [[concepts/deterministik-fallback]]
