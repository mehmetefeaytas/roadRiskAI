---
title: product/priority.py — belediye Top-N önceliklendirme
category: source
tags: [product, ksi, top-n, emerging-risk, proaktif, explain, interventions]
source: raw/code/product-priority.py
date: 2026-07-18
status: active
---

# product/priority.py — belediye Top-N önceliklendirme

## TL;DR

Belediye için Top-N segment önceliklendirmesi üretir. Sıralama önce **KSI modeli**
(şiddet-ağırlıklı Tweedie yüzdelik skoru) ile yapılır; KSI artifact'ı yoksa dürüstçe
**P(kaza)** skoruna geri düşülür ve hangi skorun kullanıldığı yanıtta `ranking` alanıyla
beyan edilir. Her Top-N segmentine SHAP tabanlı faktör açıklaması (`explain`) ve kural
tabanlı karşı-önlem önerisi (`interventions.suggest`) eklenir. **Emerging-risk rozeti**:
son 365 günde HİÇ kazası olmayan ama model skoru yüksek (dağılım p90 üstü) segment —
klasik reaktif hotspot analizinin göremeyeceği aday; proaktif yaklaşımın ürünleşmiş hâli.

## Ana sorumluluklar

- **Skorlama ve sıralama:** `top_priorities` `risk_svc.score_all(t)` çağırır; `ksi_svc`
  varsa `ksi_svc.score_all(t)` ile birleştirip `ksi_score`'a göre sıralar (`ranking="ksi"`),
  yoksa `risk_score`'a göre sıralar (`ranking="crash_prob"`, `logger.warning` ile uyarır).
- **Geçmiş kaza penceresi:** `_hist_365d_by_segment` matched kazalardan t'den önceki son
  365 gündeki segment başına kaza sayısını çıkarır.
- **Emerging tespiti:** Kullanılan sıralama skoru üzerinden p90 eşiği hesaplanır;
  `emerging = (hist_crash_365d == 0 and skor >= p90)`.
- **Açıklama + önlem:** Top-N segment için `explain_mod.explain_batch(..., top_k=3)`
  faktörleri, `interventions.suggest(factors)` kural tabanlı önerileri ekler.

## Tasarım ve kararlar

- **KSI birincil, P(kaza) fallback (dürüst beyan):** KSI yoksa sessizce sıralamaya devam
  edilmez — `ranking` alanı hangi skorun kullanıldığını söyler ve log uyarısı verilir.
  Bkz. [[entities/ksi-service]] · [[sources/code/models-ksi]] · [[concepts/proaktif-vs-reaktif]].
- **Emerging = proaktif ürünleşme:** Geçmiş kazaya bakan reaktif hotspot'un kaçırdığı,
  yalnız modelin öngördüğü riskli-ama-temiz segmentleri işaretler. Bkz.
  [[concepts/emerging-risk]] · [[concepts/top-n-yakalama]].
- **p90 eşiği kullanılan skor üstünden:** `score_col` `ranking`'e göre `ksi_score` ya da
  `risk_score`; eşik `np.percentile(merged[score_col], 90)` — sıralama ölçütüyle tutarlı.
- **KSI merge `how="left"`:** `ksi` sol tabloda; risk skorları (`scored`) segment_id ile
  soldan birleştirilir.
- **Skorlar tam sayı olarak dışa verilir:** `risk_score`/`ksi_score` `int(...)`; interval
  yalnız `risk_lo` mevcut ve NaN değilse `[int(risk_lo), int(risk_hi)]` eklenir.

## Öne çıkan entity'ler

- `top_priorities(risk_svc, ksi_svc, t, n=20, centroids=None)` — ana giriş; sözlük döner:
  `{"ranking", "t", "items": [...]}`.
- `_hist_365d_by_segment(matched, t)` — segment → son 365g kaza sayısı sözlüğü.
- Item alanları: `segment_id`, `risk_score`, `hist_crash_365d`, `emerging`, `factors`,
  `interventions`; koşullu `ksi_score`, `interval`, `lat`/`lng` (centroids verilirse).

## Gotcha / dikkat

- **`ranking` alanını her zaman oku:** İki farklı skorla sıralama olabilir; `ksi_score`
  yalnız `ranking == "ksi"` iken item'da bulunur.
- **`emerging` yalnız p90 üstü + sıfır geçmiş:** Eşik dağılıma bağlı **GÖRELİ**; mutlak
  bir risk eşiği değildir.
- **`interval` koşullu:** `risk_lo` yoksa veya NaN ise item'da `interval` anahtarı hiç
  bulunmaz — varlığını kontrol et. Bkz. [[entities/uncertainty-bands]].
- **`centroids` verilmezse lat/lng yok:** Haritalama için çağıran taraf centroid sözlüğü
  sağlamalı.

## Kaynaklar

- [[sources/code/product-priority]] — bu sayfanın kaynağı (`raw/code/product-priority.py`).

## İlgili

- [[entities/ksi-service]] · [[entities/risk-service]]
- [[sources/code/models-ksi]] · [[sources/code/models-explain]] · [[sources/code/product-interventions]] · [[sources/code/product-report]]
- [[concepts/emerging-risk]] · [[concepts/top-n-yakalama]] · [[concepts/proaktif-vs-reaktif]]
