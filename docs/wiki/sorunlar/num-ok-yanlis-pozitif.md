---
title: _num_ok — Yanlış Pozitif (Bağlamsız Sayı Doğrulama)
category: issue
tags: [narration, dogrulama, honesty, llm]
date: 2026-07-18
status: active
---

# _num_ok — Yanlış Pozitif (Bağlamsız Sayı Doğrulama)

## Belirti / risk
Anlatıdaki bir sayı girdide GÖRÜNMESE de, benzer büyüklükte başka bir gerçek sayıyla çakışırsa doğrulamayı geçebilir; uydurma sayı "türetilmiş" gibi kabul edilir.

## Kök neden
`narrate.py` → `_num_ok` her çıktı sayısını izin listesindeki HER sayıyla karşılaştırır (0-3 ondalık yuvarlama toleransı + işaret düşürme `abs`). Bağlam yoktur: hangi sayının hangi olguya ait olduğu bilinmez. Örn. LLM'in eklediği bir yıl, girdideki bir exposure/oran değeriyle sayısal olarak çakışırsa tolerans içinde eşleşir ve `_validate_numbers` True döner.

## Etkilenen yerler
- `product/narrate.py` → `_num_ok`, `_validate_numbers`, `_allowed_numbers`

## Öneri / durum
Kabul edilmiş bir ödünleşim (yalancı-negatifleri azaltmak için gevşek tolerans). Riski `_strip_enumeration` + 3 denemeli yeniden üretim kısmen sınırlar. Açık.

## Kaynaklar
- [[sources/code/product-narrate]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
- [[sorunlar/qwen-stokastik-kalite]]
