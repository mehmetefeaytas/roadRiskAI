---
title: routing/batch_plan.py — çok-duraklı toplu teslimat planlama
category: source
tags: [routing, batch, dijkstra, nn-2opt, sezgisel, tsp, usd-maliyet]
source: raw/code/routing-batch_plan.py
date: 2026-07-18
status: active
---

# routing/batch_plan.py — çok-duraklı toplu teslimat planlama

## TL;DR

v4 / F1 katmanı: bir depo + N teslimat noktası (50-500) verildiğinde durakları persona
USD maliyet dengesiyle **sıralar** ve gerçek rota bacaklarını döner. Tek rota motoru
(`safe_route`) çok-duraklı planlamayı desteklemediğinden bu katman eklenir. Graf `t`
anında `annotate_risk` ile **BİR kez** risklendirilir; her benzersiz düğümden **tek**
`single_source_dijkstra` çağrısıyla hem maliyet matrisi hem gerçek yollar alınır (N+1
Dijkstra, pairwise (N+1)² değil). Sıralama açgözlü en-yakın-komşu (NN) + delta-tabanlı
2-opt **SEZGİSELİ**dir; optimal turu **GARANTİ ETMEZ** (`method: "nn_2opt"` ile dürüstçe
beyan edilir). Bağımlılıksızdır — OR-tools kullanılmaz.

## Ana sorumluluklar

- **Tek risklendirme:** `plan_batch` başlangıçta `safe_route.annotate_risk`'i bir kez
  çağırır; `w_cost` kenar maliyeti grafa yerinde işlenir, N leg için tekrarlanmaz.
- **En yakın düğüm eşleme:** Depo + duraklar `osmnx.distance.nearest_nodes` ile grafın
  düğümlerine eşlenir (`X=lng, Y=lat`).
- **Maliyet matrisi + yollar:** Her **benzersiz** düğümden tek `nx.single_source_dijkstra`
  (`weight="w_cost"`) ile hem mesafe sözlüğü (`dist_map`) hem yol sözlüğü (`path_map`)
  toplanır.
- **Sıralama:** `_nn_order` (depodan başlayan açgözlü NN) sonucu `_two_opt` ile iyileştirir.
- **Bacak kurma:** Ziyaret sırasındaki ardışık noktalar `safe_route._summarize_path` ile
  RouteLeg'lere çevrilir; her bacak `ops_usd` (zaman+yakıt) ve `safety_usd` (kaza+suç)
  ayrışımı taşır; toplamlar biriktirilir.

## Tasarım ve kararlar

- **N+1 Dijkstra, (N+1)² değil:** `single_source_dijkstra` tek kaynaktan tüm hedeflere
  mesafeyi + yolu birlikte verdiğinden, benzersiz düğüm başına bir çağrı yeterli.
  `n_dijkstra` alanı gerçek çağrı sayısını (`len(set(nodes))`) döner.
- **Sezgisel sıralama, dürüst beyan:** NN + 2-opt yerel optimuma yakınsar, **global
  optimum garanti değildir**. Yanıtta `method: "nn_2opt"` ve `note` bunu açıkça söyler.
  Bkz. [[concepts/usd-rota-maliyeti]].
- **2-opt açık-yol varyantı:** `_two_opt` depoyu (`order[0]`) sabit tutar; `[i..k]` ters
  çevirmenin maliyet değişimini yalnız uç kenarlardan (delta) hesaplar — tam tur yeniden
  toplama yok. Sweep sayısı `_TWO_OPT_MAX_SWEEPS = 40` ile sınırlı (yakınsama + büyük N
  zaman koruması); sınıra ulaşılırsa `logger.info` ile loglanır.
- **Maliyet = persona USD:** Birim fiyatlar config **VARSAYIM**'ı (model çıktısı değil),
  risk **GERÇEK** modelden — `note` alanında beyan edilir. Bkz. [[entities/cost-model]].
- **Depo indeks 0:** `pts = [depot, *stops]`; `ordered_stops` içinde depo `stop_index = -1`,
  duraklar orijinal 0-tabanlı indeksleriyle ziyaret sırasında döner.

## Öne çıkan entity'ler

- `plan_batch(svc, graph, depot, stops, t, persona, crime, risk_map)` — ana giriş;
  sözlük döner ya da rota kurulamıyorsa (`path is None`) `None`.
- `_nn_order(n, cost)` — depodan başlayan açgözlü en-yakın-komşu sırası.
- `_two_opt(order, cost)` — delta-tabanlı açık-yol 2-opt; `n < 4` ise dokunmaz.
- `cost(i, j)` (iç kapanış) — aynı düğüme düşen noktalarda 0.0, yoksa `dist_map`'ten
  (ulaşılamaz → `INF`).
- `MAX_STOPS = 500` · `_TWO_OPT_MAX_SWEEPS = 40` · `INF = float("inf")`.

## Dönüş yapısı

```
{"ordered_stops": [{"order","stop_index","lat","lng"}...],
 "legs": [RouteLeg + ops_usd + safety_usd ...],
 "total": {"distance_m","time_min","ops_usd","safety_usd","total_usd"},
 "method": "nn_2opt", "note": "...", "n_dijkstra": int, "elapsed_ms": int}
```

## Gotcha / dikkat

- **MAX_STOPS = 500:** `len(stops) > 500` → `ValueError`; boş liste → `ValueError`.
  Sınır API katmanında da uygulanır (`BatchPlanRequest.stops` max_length=500).
- **Aynı düğüme düşen noktalar:** Yakın iki durak aynı `nearest_node`'a düşerse sıfır
  bacak atlanır (`if na == nb: continue`); `ordered_stops`'ta yine görünürler.
- **Ulaşılamaz bacak → tüm plan None:** Ziyaret sırasında herhangi bir bacağın yolu
  yoksa `logger.error` + `return None` — kısmi plan dönmez.
- **`osmnx nearest_nodes X=lng, Y=lat`:** Noktalar `(lat, lng)` olduğundan `X=lng, Y=lat`
  verilir; karıştırmak yanlış düğüm seçtirir. Bkz. [[sorunlar/koordinat-lat-lng-tuzagi]].
- **`annotate_risk` grafı kalıcı değiştirir:** Aynı graf tekrar kullanılacaksa önce
  kopyalanmalı. Bkz. [[sorunlar/annotate-risk-yerinde-degistirme]].

## Kaynaklar

- [[sources/code/routing-batch_plan]] — bu sayfanın kaynağı (`raw/code/routing-batch_plan.py`).

## İlgili

- [[entities/batch-plan]] · [[entities/cost-model]] · [[sources/code/routing-safe_route]] · [[sources/code/api-main]]
- [[concepts/usd-rota-maliyeti]]
