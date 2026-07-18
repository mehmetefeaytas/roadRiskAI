---
title: models/predict.py — Paylaşımlı Skorlama Servisi (RiskService)
category: source
tags: [serving, skorlama, risk-service, parite, what-if]
source: raw/code/models-predict.py
date: 2026-07-18
status: active
---

# models/predict.py — Paylaşımlı Skorlama Servisi (RiskService)

## TL;DR
Paylaşımlı skorlama servisi: (segment, zaman) girdisini 0-100 risk skoruna çevirir. `RiskService` dataclass'ı modeli, kalibratörü ve tabloları bir kez belleğe yükler ve tekrar tekrar skorlar. Merkez ilke serving-eğitim paritesidir: özellikler `build_table._add_*` fonksiyonları yeniden kullanılarak üretilir, böylece eğitim ile serving arasında drift imkânsızlaşır. API, rota ve XAI bu servisi tüketir.

## Ana sorumluluklar
- **Yükleme:** `load` ile model + kalibratör + tablolar bir kez belleğe alınır; komşuluk CSR yapısı da yüklemede bir kez kurulur.
- **Skorlama:** `score`, `score_all`, `risk_by_segment` ile tekil/toplu skorlama; `score_timeline` ile zaman serisi.
- **Özellik satırı:** `feature_row` bir segment/zaman için özellik vektörünü üretir.
- **What-if override:** `_apply_overrides` ile yol öznitelikleri (`_OVERRIDABLE = (maxspeed_kph, highway, lanes)`) değiştirilerek karşı-olgu simülasyonu yapılır.
- **Belirsizlik:** Skorların yanında belirsizlik bantları döndürülür.

## Tasarım ve kararlar
- **`_add_*` yeniden kullanımı:** Özellik üretimi eğitimle aynı fonksiyonlardan gelir; eğitim-serving drift'i imkânsızdır. Bkz. [[concepts/serving-egitim-paritesi]].
- **Geri uyumlu meta yükleme:** POI/exposure özellikleri yalnızca `feature_meta`'da tanımlıysa yüklenir (eski artefaktlarla geri uyum). Bkz. [[concepts/graceful-degradation]].
- **Override yalnız yolu etkiler:** What-if override yalnızca `_add_road` çıktısını değiştirir; komşuluk ve tarihsel kaza geçmişine bağlı özellikler dokunulmadan bırakılır (dürüstlük). Bkz. [[decisions/override-yalniz-yol-etkiler]].
- **Override kopyada:** Override `segments` kopyasında uygulanır; parquet'e dokunulmaz. Bkz. [[concepts/karsi-olgu-simulasyon]].

## Öne çıkan entity'ler
- [[entities/risk-service]] — `RiskService` dataclass'ı; skorlama servisinin ana nesnesi.
- [[entities/risk-calibrator]] — 0-100 skor kalibrasyonu.
- [[entities/uncertainty-bands]] — belirsizlik bantları.
- [[entities/catboost]] — model çekirdeği.
- [[entities/map-match]] — segment eşleme.
- [[entities/adjacency]] — komşuluk (CSR) yapısı.

## Gotcha / dikkat
- **Private API kırılganlığı:** Skorlama `build_table._add_*` fonksiyonlarının özel (private) imzalarına bağlıdır; bu imzalar değişirse serving sessizce bozulabilir. Bkz. [[sorunlar/private-api-kirilganligi]].
- **`_feature_frame` vs `score_timeline` çoğaltması:** İki yolda özellik üretim mantığı tekrarlanır; özellikle override `score_timeline`'da uygulanmaz. Bkz. [[sorunlar/feature-frame-cogaltma]].
- **`strict=True` zip:** Uzunluk uyuşmazlıklarını sessiz kırpma yerine hata olarak yakalamak için `zip(..., strict=True)` kullanılır.

## Kaynaklar
- Kaynak kod: `raw/code/models-predict.py` → `src/roadrisk/models/predict.py`

## İlgili
- [[concepts/serving-egitim-paritesi]]
- [[concepts/karsi-olgu-simulasyon]]
- [[concepts/belirsizlik-bandi]]
- [[concepts/graceful-degradation]]
- [[decisions/override-yalniz-yol-etkiler]]
- [[sources/code/features-build_table]]
- [[sources/code/models-baseline]]
- [[sources/code/api-main]]
