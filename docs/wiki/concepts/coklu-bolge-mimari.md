---
title: Çoklu-bölge mimari
category: concept
tags: [config, bolge, deep-merge, api]
date: 2026-07-18
status: active
---

# Çoklu-bölge mimari

## Tanım
Çoklu-bölge mimari, tek kod tabanının beş Kaliforniya şehrini (San Francisco, Los Angeles, Oakland, Sacramento, San Jose) taban config + bölge-özel config birleşimiyle desteklemesidir. Bölge değişimi yalnız farklılaşan anahtarları tanımlar; tekrar yok.

## RoadRisk'te nasıl kullanılıyor
`load_config` `config/config.yaml` tabanını okur; bir bölge verildiyse `config/regions/<region>.yaml`'ı `_deep_merge` ile ÜZERİNE derin-birleştirir (override kazanır, listeler değiştirilir). Bölge seçimi `region` parametresi > `ROADRISK_REGION` env ile yapılır. API tarafında (`main.py`) `ROADRISK_REGIONS` virgüllü listesi TÜM bölgeleri tek süreçte yükler; ilk eleman BİRİNCİL bölgedir ve `region` verilmeyen istekler ona gider. Her bölge kendi `RegionState`'ini (model, graf, suç katmanı, önbellek) taşır; `resolve_models_dir` bölge artefakt dizinini çözer.

## Anahtar noktalar
- Derin-birleştirme: iç içe dict'ler birleşir, listeler ezilir (bkz. ilgili sorun).
- Tek süreç, çok bölge; birincil bölge geri uyumlu varsayılan.
- Bölge yüklenemezse atlanır; birincil yüklenemezse süreç durur.

## Kaynaklar
- [[sources/code/config]]
- [[sources/code/api-main]]

## İlgili
- [[entities/region-state]]
- [[decisions/coklu-bolge-tek-surec]]
- [[sorunlar/deep-merge-liste-ezme]]
