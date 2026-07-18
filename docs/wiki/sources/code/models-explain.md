---
title: models/explain.py — Faz 5 SHAP Açıklanabilirlik
category: source
tags: [shap, aciklanabilirlik, catboost, faktor, faz5]
source: raw/code/models-explain.py
date: 2026-07-18
status: active
---

# models/explain.py — Faz 5 SHAP Tabanlı Açıklanabilirlik

## TL;DR
Her (segment, zaman) için modelin ürettiği risk skorunu, o tahmine en çok katkı yapan özniteliklere ayrıştırır. SHAP değerleri **CatBoost'un NATIVE yöntemiyle** hesaplanır (`get_feature_importance(..., type="ShapValues")`); `shap` kütüphanesi kategorik öznitelikle (highway, weather_code) sorun çıkardığı için kullanılmaz. `top_k` insan-okunur faktör, `FEATURE_LABELS` (Türkçe etiketler) ve `_FORMATTERS` (değer-ifadeleri) ile üretilir. Açıklamalar GERÇEK SHAP değerlerinden gelir — hiçbir katkı/yön elle gömülü değildir. `explain_batch` demo bölgesini tek `Pool`'da toplu hesaplar (API ön-hesaplama performansı).

## Ana sorumluluklar
- **Toplu açıklama (`explain_batch`):** Segment listesinin özellik çerçevesini tek seferde kurar; olasılık (`predict_proba`), risk skoru (`calibrator.risk_score`) ve SHAP değerlerini tek `Pool` üzerinden hesaplar; `{segment_id: explain-dict}` döner.
- **Tek açıklama (`explain`):** Bir (segment, zaman) için risk skoru + `top_k` risk sürücüsü döner (aslında `explain_batch` tek-elemanlı çağrısı).
- **Faktör türetme (`_factors_from_shap`):** SHAP vektöründen en büyük |shap| olan `top_k` özelliği seçer; `contribution_pct` bu top_k içinde 100'e normalize edilir; `direction` SHAP işaretinden ("artırıcı"/"azaltıcı").
- **İnsan-okunur biçimleme:** `FEATURE_LABELS` özellik→Türkçe etiket; `_FORMATTERS` ham değer→anlamlı ifade ("saat 18:00", "hafta sonu", "12 mm yağış"); `_LABEL_ONLY` türetilmiş (döngüsel/etkileşim) özelliklerde yalnız etiket gösterir; `_summary` tek satırlık özet üretir.

## Tasarım ve kararlar
- **CatBoost native ShapValues, shap kütüphanesi değil:** `shap` kategorik özniteliklerle (highway, weather_code) sorun çıkarır; native yöntem doğru katkıları verir.
- **Açıklamalar gerçek SHAP'tan:** Hiçbir katkı/yön elle gömülü değil; `direction` ve `contribution_pct` tamamen SHAP çıktısından türetilir. Bkz. [[decisions/narration-sayi-uretmez|sayı üretmeyen sunum]].
- **Base value düşürülür:** `get_feature_importance` çıktısının son sütunu base value'dur; öznitelik katkıları için `shap_values[:, :-1]` alınır.
- **top_k içi normalizasyon:** `contribution_pct` yalnızca seçilen top_k faktörün |shap| toplamına göre 100'e normalize edilir (tüm özellikler değil) — okunabilir yüzdeler.
- **Tek Pool ile ön-hesaplama:** Faz 6 API'si demo bölgesini `explain_batch` ile toplu hesaplayıp hızlı sunar.

## Öne çıkan entity'ler
- [[entities/risk-service]] — `RiskService`; `features`, `model`, `calibrator`, `_feature_frame` sağlar.
- [[entities/catboost]] — native `ShapValues` kaynağı.
- [[entities/risk-calibrator]] — `risk_score` ile olasılığı 0-100'e çevirir.
- [[entities/config-nesnesi]] — `baseline.CAT_FEATURES` kategorik indeks çıkarımı.

## Gotcha / dikkat
- `_raw_value` NaN'ı `None`'a çevirir (JSON uyumu); değer yoksa `_value_expr` "... bilinmiyor" der.
- `_LABEL_ONLY` kümesindeki türetilmiş öznitelikler (hour_sin/cos, precip_x_dark vb.) ham değer göstermeden yalnız etiketle sunulur — kullanıcıya anlamsız sayılar gösterilmez.
- `contribution_pct` GÖRELİ pay olduğundan mutlak katkı değildir; toplam 100 sadece seçilen top_k içinde geçerlidir.
- Kategorik indeks (`_cat_feature_idx`) eğitim kolon SIRASINA bağlıdır; feature sırası değişirse Pool yanlış kategorikleri işaretler.

## Kaynaklar
- Kaynak kod: `raw/code/models-explain.py` → `src/roadrisk/models/explain.py`

## İlgili
- [[sources/code/models-predict]]
- [[sources/code/product-priority]]
- [[sources/code/product-interventions]]
- [[sources/code/models-baseline]]
