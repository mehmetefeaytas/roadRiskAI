---
title: İzotonik kalibrasyon
category: concept
tags: [kalibrasyon, olasilik, risk-skoru, isotonic]
date: 2026-07-18
status: active
---

# İzotonik kalibrasyon

## Tanım
İzotonik kalibrasyon, modelin ham olasılık çıktısını monoton (azalmayan) bir eşlemeyle gerçek gözlem frekansına yaklaştıran parametresiz bir düzeltmedir. Amaç, "0.3 dediğinde gerçekten ~%30 olsun" güvenilirliğini sağlamaktır.

## RoadRisk'te nasıl kullanılıyor
`RiskCalibrator` bir `sklearn.isotonic.IsotonicRegression` (out_of_bounds="clip", 0–1 sınırlı) sarmalar. `fit` ham olasılık → hedef üzerine izotonik eğri öğrenir; `risk_score` ise kalibre olasılığı `100 * P(kaza)` ile 0–100 tam sayı risk skoruna eşler (`np.clip(round(...), 0, 100)`). Eğri `calibrator.json` içine `x`/`y` eşik listeleri olarak serileştirilir ve serving'de yeniden kurulur. Dikkat: raporlanan kalibrasyon eğrisi HAM olasılıklarla çizilir (dürüstlük); izotonik yalnız 0–100 eşlemesi için fit edilir.

## Anahtar noktalar
- Monoton dönüşüm → sıralama korunur, yalnız ölçek düzelir.
- 0–100 risk skoru tüm ürün katmanlarının (harita/rota/prim) ortak ölçeğidir.
- Kalibratör bir JSON artefaktıdır; model dosyasından ayrı taşınır.

## Kaynaklar
- [[sources/code/models-baseline]]

## İlgili
- [[entities/risk-calibrator]]
- [[concepts/belirsizlik-bandi]]
