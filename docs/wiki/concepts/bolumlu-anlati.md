---
title: Bölümlü anlatı
category: concept
tags: [narration, rapor, llm, format]
date: 2026-07-18
status: active
---

# Bölümlü anlatı

## Tanım
Bölümlü anlatı, rapor gövdesindeki doğal dil özetini serbest paragraf yerine üç sabit başlık altında yapılandıran narration varyantıdır. Başlıklar sabit metindir (sayı içermez), böylece okunabilir bir rapor yapısı sağlarken sayı doğrulama filtresini bozmaz.

## RoadRisk'te nasıl kullanılıyor
`detail=True` iken `_build_prompt` `_SYSTEM_DETAILED` sistem promptunu kullanır ve LLM'den çıktısını TAM OLARAK üç başlık altında ister: `Durum değerlendirmesi`, `Öne çıkan bulgular`, `Önerilen aksiyon` (`_SECTION_HEADERS`). Aynı beş dürüstlük kuralı korunur (sayı uydurma, hesap yapma, yorum ekleme yok). Başlıklar sabit olduğundan içlerindeki sayılar yine `_validate_numbers`'tan geçer. LLM kapalıyken `deterministic_summary(detail=True)` aynı üç başlıkla fallback verir.

## Anahtar noktalar
- Üç başlık sabittir; başlık önüne sıra numarası konmaz.
- Başlıklar sayı içermez → doğrulama filtresi etkilenmez.
- Fallback de aynı bölümlü yapıyı taşır (tutarlı rapor iskeleti).

## Kaynaklar
- [[sources/code/product-narrate]]
- [[sources/code/product-reports]]

## İlgili
- [[concepts/sayi-dogrulama-filtresi]]
