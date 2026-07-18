---
title: Lint Raporu
category: synthesis
tags: [lint, saglik-kontrolu]
date: 2026-07-18
status: active
---

# Lint Raporu — 2026-07-18 (2. tur)

Mekanik sağlık kontrolü (stdlib script). **Otomatik düzeltme yapılmadı, yalnız raporlandı.**

## Özet

| Kontrol | Sonuç |
|---|---|
| İçerik sayfası | 106 |
| Kaynak modül (sources/code) | 33 |
| Toplam wikilink | 851 |
| Kırık link | **0** (aşağıdaki nota bakınız) |
| Frontmatter eksik | **0** |
| Orphan (gelen linki olmayan) | **0** (index.md/log.md hariç) |
| Çelişki işaretli sayfa | 0 |

`CLAUDE.md` şema dosyasıdır (format örneği ifadeleri içerir) ve içerik taramasından
hariç tutulur. Bu raporun kendisi de biçim-örneği kelimeler içerdiğinden linter'da
tarandığında yanıltıcı eşleşme üretebilir; gerçek içerik sayfalarında kırık link yoktur.

## Bulgular

Mekanik kontrollerde **kritik bulgu yok**. Tüm wikilink'ler bir içerik sayfasına
çözülüyor; her sayfa YAML frontmatter taşıyor; her içerik sayfasının en az bir gelen
linki var (orphan yok).

## Kapsam durumu

İlk turda yalnızca en iyi 10 çekirdek modül ingest edilmişti. Kod tabanının tam
okunmasının ardından **kalan 23 modül de ingest edildi** — kaynak kapsamı artık
33 modül:

- **data/** (7): crashes, crime, weather, exposure, roads, ingest, update
- **features/** (5): build_table, map_match, adjacency, crime_index, poi
- **models/** (10): baseline, predict, crime_model, backtest, ksi, uncertainty,
  explain, stgnn, stgnn_service, pricing
- **routing/** (3): safe_route, cost_model, batch_plan
- **product/** (5): narrate, reports, report, priority, interventions
- **api/** (2): main, schemas · **config** (1)

Böylece bir önceki lint raporundaki "kendi kaynak sayfası olmayan entity" boşlukları
(ksi-service, stgnn-service, crime-index, map-match, adjacency, cost-model, batch-plan,
uncertainty-bands vb.) kapandı.

## Kalan küçük gözlemler (öneri, hata değil)

- Bazı yeni kaynak sayfalarının işaret ettiği kavramların ayrı entity sayfası yok
  (ör. SHAP açıklayıcı, pricing servisi, road-graph). Kaynak sayfaları bu boşluğu
  özetleyerek kısmen doldurur; istenirse ileride entity sayfası açılabilir.
- Trivial `__init__.py` modülleri ve büyük veri/rapor JSON dosyaları bilinçli olarak
  ingest kapsamı dışıdır.

## Kontrol yöntemi

Ağsız stdlib lint: her markdown sayfadaki Obsidian wikilink'leri toplanır, tam-yol
veya stem eşleşmesiyle çözülür; çözülemeyen kırık, gelen-link sayısı sıfır olan orphan
sayılır.
