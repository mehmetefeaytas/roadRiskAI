---
title: Karşı-olgu simülasyon (what-if)
category: concept
tags: [what-if, simulasyon, override, GÖRELİ, dürüstlük]
date: 2026-07-18
status: active
---

# Karşı-olgu simülasyon (what-if)

## Tanım
Karşı-olgu (counterfactual) simülasyon, bir yol özniteliğini (hız limiti / yol tipi / şerit) bellekte geçici değiştirip "ya böyle olsaydı?" risk skorunu üreterek müdahalelerin göreli etkisini gösterir. Çıktı GÖRELİdir; "önlenen kaza/can" gibi mutlak sayı ÜRETMEZ (dürüstlük kuralı).

## RoadRisk'te nasıl kullanılıyor
`RiskService.score(..., overrides)` verildiğinde `_apply_overrides` yalnız YOL özniteliğini (`_OVERRIDABLE`: maxspeed_kph/highway/lanes) değiştirilmiş bir segments KOPYASI kullanır; parquet'e dokunulmaz. Önemli: komşu-kaza propagasyonu ve tarihsel sayımlar override'dan ETKİLENMEZ, çünkü bunlar kaza geçmişine bağlıdır, yol tasarımına değil (dürüst davranış). `/simulate` endpoint'i ÖNCE/SONRA risk ve KSI farkını döner; risk = kalibre P(kaza) 0–100, KSI = yüzdelik.

## Anahtar noktalar
- Yalnız yol öznitelikleri override edilir; geçmiş sabit kalır.
- Bellekte kopya; kalıcı veri değişmez.
- Mutlak "önlenen kaza" iddiası yok (GÖRELİ).

## Kaynaklar
- [[sources/code/models-predict]]
- [[sources/code/api-main]]

## İlgili
- [[decisions/override-yalniz-yol-etkiler]]
- [[entities/risk-service]]
