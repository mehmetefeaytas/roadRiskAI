---
title: models/crime_model.py — WP3 Suç Katmanı Modeli
category: source
tags: [model, suc, catboost, indeks, dogrulama]
source: raw/code/models-crime_model.py
date: 2026-07-18
status: active
---

# models/crime_model.py — WP3 Suç Katmanı Modeli ve İndeks Karşılaştırması

## TL;DR
WP3 suç katmanı: eğitilmiş bir CatBoost suç tahmin modelinin, tarihsel yoğunluk indeksini (crime_index) AYNI test satırlarında (H1 2023) geçip geçmediğini uydurmasız ölçer. SFPD olaylarını yol segmentlerine snap eder, pozitif/negatif tablo kurar, sızıntı-güvenli suç geçmişi özellikleri üretir, zamansal holdout ile eğitir ve indeksle karşılaştırır. Varsayılan serviste İNDEKS kullanılır; model yalnızca opsiyoneldir.

## Ana sorumluluklar
- **`snap_crime_to_segments`:** SFPD suç olaylarını en yakın yol segmentine `sjoin_nearest` ile atar.
- **`build_crime_table`:** (segment_id, saat) pozitiflerini ve segment / günün-saati eşlenmiş negatifleri içeren tabloyu kurar.
- **Sızıntı-güvenli özellikler:** Suç geçmişi özniteliklerini hedefe sızdırmadan üretir.
- **`train_crime_model`:** Zamansal holdout ile CatBoost modelini eğitir.
- **`compare_with_index`:** Model ile indeksi aynı test satırlarında PR-AUC / ROC-AUC ve Spearman ile kıyaslar.

## Tasarım ve kararlar
- **Suç modeli ortogonal:** Kaza ve hava sinyalleri suç modeline girmez; suç katmanı ayrı/ortogonal tutulur. Bkz. [[decisions/suc-modeli-ortogonal]].
- **Negatifler segment + saat eşlenmiş:** Negatif örnekler pozitiflerle aynı segment ve saat dağılımından çekilir. Bkz. [[concepts/negatif-ornekleme]].
- **Sızıntı korumaları:** `crime_count`, `segment_id` gibi sütunlar özellik olarak dışlanır; `sjoin` tarafında `side="left"` sızıntıyı önler. Bkz. [[concepts/sizinti-guvenligi]].
- **Varsayılan indeks:** Serviste model yerine indeks kullanılır (etik temkin + determinizm); model `crime.serve_model=true` ile opsiyonel olarak açılır. Bkz. [[decisions/suc-katmani-indeks-varsayilan]].

## Öne çıkan entity'ler
- [[entities/crime-model-service]] — `CrimeModelService`; [[entities/crime-index]] ile aynı arayüzü sunar, yüzdelik-sıra skoru üretir, 32 girişlik önbellek tutar.
- [[entities/crime-index]] — tarihsel yoğunluk indeksi (varsayılan servis katmanı).
- [[entities/catboost]] — suç tahmin modeli çekirdeği.
- [[entities/map-match]] — olay-segment eşleme.
- [[entities/adjacency]] — komşuluk yapısı.

## Gotcha / dikkat
- **Düşük Spearman "çelişki değildir":** Model kısa vadeli tempoyu (ne zaman), indeks ise kronik seviyeyi (nerede sürekli yüksek) yakalar; düşük korelasyon iki farklı sinyali yansıtır, tutarsızlık anlamına gelmez.
- **`sjoin_nearest` eşit mesafe dedupe:** Eşit uzaklıktaki birden çok segment eşleşmesi tekilleştirilmelidir.
- **Suç indeksi kavramı:** Bkz. [[concepts/suc-indeksi]].

## Kaynaklar
- Kaynak kod: `raw/code/models-crime_model.py` → `src/roadrisk/models/crime_model.py`

## İlgili
- [[concepts/suc-indeksi]]
- [[concepts/sizinti-guvenligi]]
- [[concepts/negatif-ornekleme]]
- [[concepts/zamansal-holdout]]
- [[sources/code/features-build_table]]
- [[sources/code/models-baseline]]
