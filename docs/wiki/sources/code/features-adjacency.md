---
title: features/adjacency.py — segment komşuluğu
category: source
tags: [feature-engineering, faz2, adjacency, csr, graph, catboost, stgnn]
source: raw/code/features-adjacency.py
date: 2026-07-18
status: active
---

# features/adjacency.py — segment komşuluğu

## TL;DR

Segment komşuluğunu tanımlar: **bir kavşak düğümünü (u veya v) paylaşan segmentler komşudur.**
İki biçimde sunar — komşu-listesi sözlüğü (`neighbor_map`) ve simetrik seyrek komşuluk matrisi
(`adjacency_csr`, CSR). Matris, komşu sinyalinin `A @ vektör` seyrek çarpımıyla vektörize
propagasyonunu sağlar. Hem CatBoost komşu-propagasyon özniteliği (`build_table`) hem STGNN
(`stgnn`) bu ortak komşuluk tanımını kullanır ([[concepts/ozellik-muhendisligi-boru-hatti]]).

## Ana sorumluluklar

- **Komşu listesi (`neighbor_map`):** segment tablosundan (`segment_id`, `u`, `v`) her düğümü
  ona bağlı segmentlere eşler, sonra aynı düğümü paylaşan tüm segment çiftlerini komşu olarak
  toplar. Çıktı `{segment_id: sıralı komşu segment_id listesi}` (kendisi hariç, `a != b`).
- **Seyrek matris (`adjacency_csr`):** aynı komşuluğu simetrik `csr_matrix` olarak kurar;
  `A[i, j] = 1 ⇔ i ve j bir kavşak düğümü paylaşır (i ≠ j)`. `segment_id → satır indeksi`
  eşlemesini de döndürür. Vektörize komşu agregasyonu için tasarlanmıştır.

## Tasarım ve kararlar

- **Kavşak-paylaşımlı komşuluk:** komşuluk geometrik yakınlık değil, **topolojik** — ortak uç
  düğüm. Bu, yol ağının gerçek bağlantı yapısını yansıtır.
- **İki tüketici, tek tanım:** CatBoost feature'ı ve STGNN aynı komşuluğu paylaşır; komşuluk
  mantığının tek yerde tanımlı olması tutarlılık sağlar.
- **CSR = vektörize propagasyon:** `A @ hist_vektörü` ile komşu kaza sinyali tek seyrek çarpımda
  toplanır (satır-satır Python döngüsü yerine); `build_table`'ın tek-t hızlı yolu bunu kullanır.
- **Tembel bağımlılık:** `numpy`/`scipy` yalnız `adjacency_csr` içinde import edilir; ağır
  bağımlılıklar sadece gerektiğinde yüklenir.
- **Deterministik komşu sırası:** `neighbor_map` komşuları `sorted(...)` ile sıralı döndürür.

## Öne çıkan entity'ler

- `neighbor_map(segments) -> dict[str, list[str]]` — segment → komşu segment_id listesi.
- `adjacency_csr(segments) -> tuple[csr_matrix, dict[str, int]]` — simetrik CSR komşuluk matrisi
  + `segment_id → satır indeksi` eşlemesi.

## Gotcha / dikkat

- **Zorunlu kolonlar:** segment tablosunda `segment_id`, `u`, `v` bulunmalıdır; yoksa `zip(...,
  strict=True)` veya sözlük erişimi hata verir.
- **Segment sırası indeksi belirler:** `adjacency_csr`'deki satır/sütun indeksi `list(segments
  ["segment_id"])` sırasına bağlıdır; matris ile propagasyon yapılan vektör aynı segment sırasına
  hizalı olmalı, aksi halde sessiz sapma olur (bkz. [[concepts/serving-egitim-paritesi]]).
- **Simetri komşu sayımına bağlı:** matris simetriktir çünkü `neighbor_map` çift yönlü kurar;
  komşuluk tanımı değişirse `build_table` ve `stgnn` aynı anda etkilenir.

## Kaynaklar

- [[sources/code/features-adjacency]] — bu sayfanın kaynağı (`raw/code/features-adjacency.py`).

## İlgili

- [[entities/adjacency]]
- [[sources/code/features-build_table]] · [[sources/code/models-predict]] · [[sources/code/models-stgnn]]
- [[concepts/ozellik-muhendisligi-boru-hatti]]
- [[sources/code/features-map_match]]
