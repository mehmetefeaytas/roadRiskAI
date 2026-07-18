---
title: Dürüstlük Sözleşmesi
category: synthesis
tags: [durustluk, etiketleme, metrik]
date: 2026-07-18
status: active
---

# Dürüstlük Sözleşmesi

## Tez

RoadRisk AI'ın en katı tasarım kısıtı **metrik uydurmama**dır. Sistemde görünen her
sayı ya gerçek bir model çıktısıdır ya da türü açıkça etiketlenmiş bir varsayım/kuraldır.
Bu sözleşme koda, testlere ve UI'ya gömülüdür; kod incelemesinde ve raporlarda tutarlı
etiketlerle görünür.

## Etiketler

| Etiket | Anlamı | Örnek yer |
|---|---|---|
| **GERÇEK** | Eğitilmiş modelden ölçülmüş çıktı | risk skoru, [[entities/backtest-json]] metrikleri |
| **SİMÜLE** | Sentetik / örneklenmiş veri | [[concepts/negatif-ornekleme|negatif örnekler]] |
| **KURAL** | Sabit kural / heuristik | hava uyarıları (eşik), suç kapsam beyanı |
| **VARSAYIM** | Config'teki açık aktüeryal/iş varsayımı | sigorta prim katsayıları, [[concepts/usd-rota-maliyeti|USD maliyet]] ağırlıkları |
| **GÖRELİ** | Persentil/karşılaştırmalı, mutlak değil | [[concepts/suc-indeksi|suç indeksi]] yüzdeliği, [[concepts/karsi-olgu-simulasyon|simülasyon]] farkı |
| **NARRATION** | LLM'in gerçek sayılar üzerine yazdığı düzyazı | [[sources/code/product-narrate|anlatı]] çıktısı |

## Savunma katmanları

1. **Eğitim/değerlendirme dürüstlüğü** — [[concepts/sizinti-guvenligi]],
   [[concepts/rolling-origin-backtest]], [[decisions/backtest-ground-truth-matched-crashes]];
   model kaybederse rapor bunu açıkça yazar (bkz. [[sources/code/models-backtest]]).
2. **Serving dürüstlüğü** — [[decisions/override-yalniz-yol-etkiler]]; eksik veride
   uydurma yerine [[concepts/graceful-degradation|güvenli düşme]].
3. **Sunum dürüstlüğü** — [[concepts/sunucu-tarafi-yeniden-hesaplama]]: rapor sayıları
   istemciden değil sunucudan; [[decisions/narration-sayi-uretmez]] +
   [[concepts/sayi-dogrulama-filtresi]] + [[concepts/deterministik-fallback]].
4. **Config dürüstlüğü** — [[decisions/visibility-dusuruldu]] (sahte değer üretme),
   [[decisions/narration-varsayilan-kapali]] (deterministik artefakt),
   [[decisions/config-settings-gizli-ayrimi]] (sırlar commit edilmez).

## Bilinen sınırlar

- [[sorunlar/num-ok-yanlis-pozitif]] — sayı doğrulama filtresinin yanlış-pozitif riski.
- [[sorunlar/qwen-stokastik-kalite]] — LLM kalite dalgalanması, 3 denemeli yeniden örnekleme.

## Kaynaklar
- [[sources/code/product-narrate]] · [[sources/code/models-backtest]] · [[sources/code/config]]

## İlgili
- [[syntheses/mimari-genel-bakis]] · [[syntheses/urun-katmani]] · [[syntheses/veri-ozellik-model-boru-hatti]]
