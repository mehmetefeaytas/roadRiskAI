---
title: Sayı doğrulama filtresi
category: concept
tags: [narration, llm, dürüstlük, honesty-filter]
date: 2026-07-18
status: active
---

# Sayı doğrulama filtresi

## Tanım
Sayı doğrulama filtresi, LLM'in ürettiği düzyazıdaki HER sayısal token'ın girdideki gerçek sayılardan (yuvarlama toleranslı) türetilebilir olduğunu programatik olarak denetleyen bir dürüstlük kapısıdır. Türetilemeyen tek bir sayı varsa tüm çıktı reddedilir. Böylece LLM'in "sayı halüsinasyonu" yapısal olarak engellenir.

## RoadRisk'te nasıl kullanılıyor
`_validate_numbers` çıktıdaki tüm sayıları (`_NUM_RE`) çıkarır ve `_num_ok` ile her birini izinli sayılara karşı kontrol eder: birebir eşleşme, 0–3 ondalık yuvarlama ve işaret-düşürme (delta -13.2 → "13.2 puan azaldı") kabul edilir. Satır başı sıra/madde işaretleri (`_ENUM_RE`) doğrulama öncesi temizlenir (biçim artefaktı, veri değil). Doğrulama başarısızsa LLM en fazla 3 kez yeniden örneklenir; yine geçmezse `narrate()` `None` döner ve çağıran deterministik metne düşer.

## Anahtar noktalar
- Reddetme atomiktir: bir kaçak sayı → tüm çıktı çöp.
- Yeniden örnekleme honesty'yi bozmaz (her deneme doğrulamadan geçmek zorunda).
- İşaret ve yuvarlama toleransı yanlış-pozitifi azaltır (bkz. ilgili sorun).

## Kaynaklar
- [[sources/code/product-narrate]]

## İlgili
- [[decisions/narration-sayi-uretmez]]
- [[sorunlar/num-ok-yanlis-pozitif]]
- [[concepts/deterministik-fallback]]
