---
title: models/stgnn.py — Faz 4 Spatio-Temporal GNN
category: source
tags: [stgnn, gnn, gcn, gru, graf, faz4, sizinti-guvenligi, colab]
source: raw/code/models-stgnn.py
date: 2026-07-18
status: active
---

# models/stgnn.py — Faz 4 Spatio-Temporal Graph Sinir Ağı

## TL;DR
Bir alt-graf (SF merkez koridoru, ~1073 segment) üzerinde GÜNLÜK snapshot'larla mekânsal-zamansal risk propagasyonu modeli kurar: düğüm = segment, kenar = kavşak komşuluğu, öznitelikler = günlük hava + statik yol + sızıntı-güvenli tarihsel. Model: **2× GCN (mekânsal, her gün) + GRU (zamansal) + doğrusal baş**. Hedef günlük kaza olup sızıntı-güvenli kurulur (30 günlük tarihsel yalnız geçmişe bakar: `tarr < ti`). `export_for_colab` A100 eğitimi için `.pt` demeti üretir; `train_local` CPU'da küçük ölçekte eğitip CatBoost ile DÜRÜST kıyas yapar. Çözünürlük GÜNLÜKtür (CatBoost baseline saatlik) — bu fark her yerde etiketlenir.

## Ana sorumluluklar
- **ST veri seti kurulumu (`build_st_dataset`):** Alt-graf (veya `district=None` ile TÜM AĞ) için `edge_index [2,E]`, `x [T,N,F]`, `y [T,N]`, segment_ids, dates, feature_names üretir. `_district_segments` bbox filtresi, `_adjacency` kavşak paylaşan segmentleri COO kenara çevirir, `_daily_weather` saatlik havayı günlük ortalamaya indirir.
- **Model (`build_model`):** Kompakt `STGNN` (torch_geometric `GCNConv` ×2 + `nn.GRU` + `nn.Linear`); ileri geçiş her gün mekânsal GCN uygular, GRU ile zamana yayar, `[N, T]` döner.
- **Yerel eğitim (`train_local`):** Son %20 gün test zamansal split; `BCEWithLogitsLoss` + `pos_weight` (dengesizlik); CatBoost günlük baseline (`_catboost_daily_baseline`) ile PR-AUC kıyası; checkpoint (`stgnn_weights.pt`) + `reports/stgnn_local.md` yazar.
- **Colab dışa-aktarım:** `export_for_colab` `.pt` demeti (`stgnn_bundle.pt`); `export_colab_inputs` küçük girdi parquet'leri (segments/matched/weather) yazar.

## Tasarım ve kararlar
- **Sızıntı-güvenli günlük hedef:** `hist_crash_30d` özelliği yalnız geçmiş günlere bakar (`(tarr < ti) & (tarr >= ti-30)`); hedef günün kazası özelliğe sızmaz. Bkz. [[concepts/sizinti-guvenligi]].
- **Günlük çözünürlük:** GCN+GRU günlük snapshot'larla çalışır; saatlik CatBoost'tan (Faz 3) farklıdır ve karşılaştırma yalnız aynı günlük görevde geçerlidir.
- **Dürüst kıyas, göstergesel değil:** `_write_comparison` yerel koşunun anlamlı mimari kıyası OLMADIĞINI açıkça yazar — günlük×tek-segment kaza aşırı seyrek, PR-AUC gürültülü; sayılar uydurulmaz. Asıl değer (propagasyon) A100 notebook'unda değerlendirilir.
- **İki kapsam:** `district=None` → tüm ağ (A100 checkpoint), dict → bbox alt-graf; `_DISTRICT_DEFAULT` nöbetçisi "parametre verilmedi → modül DISTRICT" ile "None → tüm ağ" ayrımını yapar.
- **Colab dışa-aktarım:** Yerel CPU eğitimi pipeline'ın uçtan uca (graf kurulum, GCN+GRU, sızıntısız hedef, export) çalıştığını doğrular; ağır eğitim A100'e taşınır.

## Öne çıkan entity'ler
- [[entities/stgnn-service]] — bu modülün eğittiği checkpoint'i servis eden katman.
- [[entities/adjacency]] — kavşak paylaşan segmentlerden COO `edge_index` üretimi (`_adjacency`).
- [[entities/catboost]] — `_catboost_daily_baseline` dürüst kıyas için.
- [[entities/config-nesnesi]] — `date_start`/`date_end`, `random_seed`, yol paths.
- [[entities/model-artefaktlari]] — `stgnn_weights.pt`, `stgnn_bundle.pt`, `reports/stgnn_local.md`.

## Gotcha / dikkat
- Alt-graf boyutu koda gömülü DISTRICT bbox'una bağlı; A100 benchmark (colab_full.py) daha büyük 6725-segment kutu kullandı — yerel ~1073 segmentle karışmamalı.
- `_adjacency` yönlü kenar üretir (a→b ve b→a ayrı); kenar sayısı çift görünür.
- GRU ardışık olduğundan parçalı çıkarımda gizli durum taşınması gerekir (serving tarafında; bkz. stgnn_service).
- `holidays.US` ve `torch_geometric` bağımlılıkları gerekir; torch/torch_geometric fonksiyon içinde lazy import edilir.
- `train_local` küçük ölçekli koşudur — PR-AUC değerleri düşük/gürültülü olabilir; bu rapor bilinçli olarak "göstergesel değil" uyarısı taşır.

## Artefaktlar
- `stgnn_weights.pt` — serving checkpoint (state_dict, mean/std, segment_ids, feature_names, dates, hidden, district)
- `stgnn_bundle.pt` — Colab ST veri seti demeti
- `segments_stgnn.parquet`, `matched_stgnn.parquet`, `weather.parquet` — Colab girdileri
- `reports/stgnn_local.md` — yerel kıyas raporu

## Kaynaklar
- Kaynak kod: `raw/code/models-stgnn.py` → `src/roadrisk/models/stgnn.py`

## İlgili
- [[sources/code/models-stgnn_service]]
- [[sources/code/models-predict]]
- [[concepts/sizinti-guvenligi]]
