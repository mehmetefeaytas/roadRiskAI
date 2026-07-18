---
title: RoadRisk AI Vault — Zaman Çizelgesi
category: synthesis
tags: [log, timeline]
date: 2026-07-18
status: active
---

# Log

Append-only. Her giriş `## [YYYY-MM-DD] <op> | <başlık>` ile başlar.
Geçerli op'lar: ingest, query, lint, create, update, note.

## [2026-07-18] create | Vault kurulumu
Klasör yapısı kuruldu (raw/code, raw/docs, sources/code, entities, concepts,
decisions, sorunlar, syntheses, archive). CLAUDE.md şeması, index.md, log.md
iskeletleri yazıldı. 10 kaynak modül raw/code/ altına sembolik link olarak bağlandı.

## [2026-07-18] ingest | 10 çekirdek modül (src/)
Ingest edilen kaynaklar (en iyi 10, boyut+önem+katman çeşitliliği ölçütüyle):
api/main.py, models/baseline.py, models/crime_model.py, models/backtest.py,
models/predict.py, features/build_table.py, routing/safe_route.py,
product/narrate.py, product/reports.py, config.py.
Oluşturulan sayfalar: 10 sources/code, 18 entities, 24 concepts, 14 decisions,
10 sorunlar. Çift yönlü çapraz-linkleme kuruldu (537 wikilink).

## [2026-07-18] note | Dürüstlük sözleşmesi işlendi
GERÇEK/SİMÜLE/KURAL/VARSAYIM/GÖRELİ/NARRATION etiket sözleşmesi
[[syntheses/durustluk-sozlesmesi]] altında dokümante edildi; hiçbir model
performans sayısı uydurulmadı, yalnız koddaki sabitler aktarıldı.

## [2026-07-18] create | Sentezler
4 sentez sayfası yazıldı: [[syntheses/mimari-genel-bakis]],
[[syntheses/veri-ozellik-model-boru-hatti]], [[syntheses/durustluk-sozlesmesi]],
[[syntheses/urun-katmani]].

## [2026-07-18] lint | İlk sağlık kontrolü
82 içerik sayfası, 537 wikilink. Kırık link 0, orphan 0, frontmatter eksik 0,
çelişki 0. Ayrıntı: [[lint-report]]. Kapsam-dışı ingest adayları raporlandı.

## [2026-07-18] ingest | Kalan 23 modül (lint adayları)
Kod tabanının tam okunmasının ardından lint raporundaki ingest adayları eklendi:
data/ (crashes, crime, weather, exposure, roads, ingest, update),
features/ (map_match, adjacency, crime_index, poi),
models/ (ksi, uncertainty, explain, stgnn, stgnn_service, pricing),
routing/ (cost_model, batch_plan), product/ (priority, interventions, report),
api/ (schemas). 23 yeni kaynak sayfası; kaynak modül kapsamı 10 → 33.
index.md güncellendi.

## [2026-07-18] lint | İkinci sağlık kontrolü
Kaynak kapsamı 33 modül. Yeniden lint sonrası ayrıntı: [[lint-report]].

## [2026-07-18] create | Eksik entity sayfaları
Kaynak sayfalarının işaret ettiği ama sayfası olmayan 4 entity açıldı:
[[entities/shap-aciklayici]], [[entities/pricing-servisi]], [[entities/road-graph]],
[[entities/persona]]. Entity kapsamı 18 → 22. index.md güncellendi.
