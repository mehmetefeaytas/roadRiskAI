---
title: Sunucu tarafı yeniden hesaplama
category: concept
tags: [rapor, dürüstlük, güvenlik, api]
date: 2026-07-18
status: active
---

# Sunucu tarafı yeniden hesaplama

## Tanım
Rapor gövdesi, istemcinin gönderdiği sayılara güvenmez. İstemci yalnız hangi raporun hangi parametrelerle isteneceğini söyler; tüm sayısal içerik ilgili compute endpoint'i sunucuda yeniden çağrılarak üretilir. Bu, istemcinin sayı manipüle edememesini garanti eden bir dürüstlük ve güvenlik desenidir.

## RoadRisk'te nasıl kullanılıyor
`/report/render` istekten yalnız `kind` + `params` alır; `_build_report_ctx` bu kind'e göre gerçek handler'ı (route, batch, pricing, claim, simulate, backtest, segment, compare, executive) SUNUCUDA yeniden çağırıp context'i taze hesaplar. Ardından `product.reports.render` HTML üretir ve arşive yazar. İstemci sayıları yanıt gövdesine hiç girmez. LLM açıksa bölümlü doğal dil özeti eklenir, kapalıysa deterministik metne düşülür.

## Anahtar noktalar
- İstemci sadece parametre verir, sayı vermez.
- Her rapor sunucuda hesaplanan gerçek çıktıdan doğar.
- Path-traversal korumalı arşiv (`/report/open`).

## Kaynaklar
- [[sources/code/api-main]]
- [[sources/code/product-reports]]

## İlgili
- [[decisions/narration-sayi-uretmez]]
