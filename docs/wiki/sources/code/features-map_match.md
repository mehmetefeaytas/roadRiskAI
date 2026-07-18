---
title: features/map_match.py — Faz 2 kaza→segment eşleme
category: source
tags: [feature-engineering, faz2, map-matching, segment, serving-egitim-paritesi, osm]
source: raw/code/features-map_match.py
date: 2026-07-18
status: active
---

# features/map_match.py — Faz 2 kaza→segment eşleme

## TL;DR

Faz 2'nin mekânsal temelini kurar: OSM grafındaki **her kenar (edge) bir "segment"**
olarak tanımlanır ve stabil bir `segment_id` alır. `build_segments` grafın kenarlarından
geometri + öznitelik taşıyan bir segment tablosu üretir; `match_crashes` her kazayı
**metrik mesafeyle** en yakın segmente bağlar ve uzak (uydurma) eşleşmeleri eler. Kritik
tasarım: rota motoru (Faz 7), öznitelik tabloları ve skorlama **aynı `segment_id`** üzerinden
konuşur — böylece eğitim ile serving aynı mekânsal birimi paylaşır
([[concepts/serving-egitim-paritesi]]).

## Ana sorumluluklar

- **Segment kimliği:** `segment_id(u, v, key)` → `"{u}_{v}_{key}"` biçiminde stabil string
  kimlik; kenar üçlüsünden deterministik türetilir.
- **Segment tablosu (`build_segments`):** grafı `ox.graph_to_gdfs` ile kenar
  GeoDataFrame'ine çevirir, öznitelik çıkarır ve `processed/segments.parquet`'e yazar.
  Kolonlar: `segment_id, u, v, key, highway, length_m, lanes, maxspeed_kph, sinuosity,
  oneway, junction_degree, is_junction, geometry` (EPSG:4326).
- **Kaza eşleme (`match_crashes`):** grafı metrik (UTM) CRS'e projekte eder, kazaları
  aynı CRS'e taşır, `ox.distance.nearest_edges(..., return_dist=True)` ile en yakın kenarı
  ve **metre cinsinden** mesafeyi bulur; `segment_id` + `snap_dist_m` ekler.
- **Eşiğe göre eleme + raporlama:** `snap_dist_m <= cfg.max_snap_distance_m` filtresi
  uygulanır, eşleşme oranı loglanır, sonuç `interim/matched_crashes.parquet`'e yazılır.

## Tasarım ve kararlar

- **OSM kenarı = segment, alt-bölme yok:** San Francisco blokları zaten ~100 m olduğundan
  uzun kenarlar sub-split EDİLMEZ. Böylece aynı graf Faz 7 rota motorunda değişmeden
  kullanılabilir; tek bir mekânsal birim tüm katmanlarda ortak kalır.
- **`junction_degree` sürekli gösterge:** uç düğümlerin maks tekil-komşu (cadde) sayısı;
  kavşak karmaşıklığının sürekli göstergesidir. `is_junction` (>= 4 yollu gerçek kavşak) SF
  grid'inde neredeyse sabit olduğundan sürekli değer daha bilgilendirici bulunmuştur.
- **Metrik CRS ile doğru mesafe:** eşleme mesafeleri metre cinsinden anlamlı olsun diye graf
  `ox.project_graph` ile UTM'e projekte edilir; kazalar `to_crs(proj_crs)` ile aynı CRS'e taşınır.
- **Dürüst eleme:** `max_snap_distance_m` üzerindeki kazalar atılır — uzaktaki bir kazayı
  zorla bir segmente yapıştırmak yerine eşleşme dışı bırakılır; eşleşme oranı raporlanır.
- **graphml string özniteliği güvenli çevrim:** `_to_float` / `_first` graphml'den gelen
  string/liste öznitelikleri güvenli float'a çevirir (liste ise ilk eleman); `sinuosity`
  eksikse varsayılan `1.0`.

## Öne çıkan entity'ler

- `segment_id(u, v, key) -> str` — kenar üçlüsünden stabil segment kimliği.
- `build_segments(cfg, graph=None)` — segment GeoDataFrame'i üretir, `segments.parquet` yazar.
- `match_crashes(cfg, graph=None, crashes=None)` — kazaları en yakın segmente bağlar,
  `matched_crashes.parquet` yazar.
- `_node_street_counts(graph)` — undirected derece (cadde sayısı) sözlüğü; `junction_degree`
  hesabında kullanılır.
- `_to_float` / `_first` — graphml öznitelik güvenli dönüştürücüleri.
- Modül sabitleri: `SEGMENTS_PARQUET`, `MATCHED_CRASHES_PARQUET`.

## Gotcha / dikkat

- **`nearest_edges` doğrusal/kd-tree maliyeti:** çok sayıda kaza için en yakın kenar araması
  büyük graflarda pahalıdır; graf her çağrıda yeniden projekte edilir (`project_graph`).
  Bkz. [[sorunlar/nearest-segment-lineer-tarama]].
- **Koordinat CRS tuzağı:** kaza ve graf aynı metrik CRS'e taşınmazsa mesafeler anlamsız olur;
  `crashes.to_crs(proj_crs)` atlanamaz. Bkz. [[sorunlar/koordinat-lat-lng-tuzagi]].
- **Eşik dışı kayıp sessiz değil ama kayıp:** `max_snap_distance_m` üzerindeki kazalar tabloya
  hiç girmez; eşiğin çok düşük seçilmesi eşleşme oranını sessizce düşürür (yalnız log).
- **Segment birimi tüm katmanların sözleşmesi:** `segment_id` biçimi değişirse rota, öznitelik
  ve skorlama katmanları eşzamanlı bozulur.

## Kaynaklar

- [[sources/code/features-map_match]] — bu sayfanın kaynağı (`raw/code/features-map_match.py`).

## İlgili

- [[entities/map-match]]
- [[sources/code/data-roads]] · [[sources/code/features-build_table]] · [[sources/code/routing-safe_route]]
- [[concepts/serving-egitim-paritesi]] · [[concepts/ozellik-muhendisligi-boru-hatti]]
- [[sorunlar/nearest-segment-lineer-tarama]] · [[sorunlar/koordinat-lat-lng-tuzagi]]
