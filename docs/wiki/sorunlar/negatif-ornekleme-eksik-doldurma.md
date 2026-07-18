---
title: Negatif Örnekleme — Hedefe Ulaşamama (max_attempts)
category: issue
tags: [negatif-ornekleme, veri, build-table, egitim]
date: 2026-07-18
status: active
---

# Negatif Örnekleme — Hedefe Ulaşamama (max_attempts)

## Belirti / risk
Örnekleme uzayı dolduğunda tablo, hedeflenen negatif sayısından az negatif içerebilir; downstream'de sabit `neg_pos_ratio` varsayımı geçersizleşir.

## Kök neden
`build_table.py` → `_sample_negatives` hedefi `n_neg = round(neg_pos_ratio * len(positives))` olarak belirler ve `max_attempts = n_neg * 50` denemeyle çakışmasız (segment_id, timestamp) çifti toplar. Uzay küçük/dolu olduğunda döngü hedefe ulaşmadan biter; sonuç yalnızca bir `logger.warning` ("Hedeflenen %d negatiften yalnızca %d örneklendi") ile bildirilir, hata fırlatılmaz.

## Etkilenen yerler
- `features/build_table.py` → `_sample_negatives`

## Öneri / durum
Downstream kodun tam oran beklememesi gerekir; gerçek oran tablodan okunmalı. Uyarı sessizce kaçırılabilir. Açık.

## Kaynaklar
- [[sources/code/features-build_table]]

## İlgili
- [[concepts/negatif-ornekleme]]
