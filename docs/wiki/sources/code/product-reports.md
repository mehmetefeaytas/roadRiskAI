---
title: product/reports.py — İstek-üzerine rapor motoru
category: source
tags: [reports, jinja2, html, narration, durustluk, facts]
source: raw/code/product-reports.py
date: 2026-07-18
status: active
---

# product/reports.py — İstek-üzerine rapor motoru

## TL;DR

Panel/model çıktısını (`ctx`) `kind`'e göre bir Jinja2 şablonuyla render ederek
standalone, zengin **HTML** rapor (Yazdır → PDF) üretir. Dokuz kind desteklenir:
route, batch, pricing, claim, simulate, segment, backtest, executive, compare. Modül
**HİÇBİR SAYI ÜRETMEZ** — `ctx`'teki, API katmanınca sunucuda yeniden hesaplanmış
gerçek değerleri tablo/açıklama olarak sunar ve narration katmanına yalnız bu gerçek
sayıları (`facts`) besler.

## Ana sorumluluklar

- **Rapor render:** `render(kind, ctx, cfg, *, generated_at, out_path)` → facts çıkar →
  `narrate(detail=True)` dener → başarısızsa `deterministic_summary` → `reports/{kind}.html.j2`
  şablonunu render eder → opsiyonel `out_path`'e yazar → HTML string döner.
- **Facts derleme:** `facts_for(kind, ctx)` `_FACTS_BUILDERS` sözlüğünden kind'e uygun
  builder'ı seçer; 9 `_facts_*` fonksiyonu ctx'ten yalnız gerçek sayıları toplar.
- **Yardımcılar:** `_env` (autoescape'li Jinja2 ortamı), `_g` (iç içe güvenli değer
  çekme), `_round` (None-koruyan yuvarlama), `REPORT_TITLES` (kind → başlık).

## Tasarım ve kararlar

- **Modül sayı üretmez (dürüstlük):** sayılar API'de sunucuda yeniden hesaplanmış
  gerçek değerlerdir; rapor yalnız sunar. Bkz. [[concepts/sunucu-tarafi-yeniden-hesaplama]],
  [[decisions/narration-sayi-uretmez]].
- **Narration None → deterministik:** LLM kapalı veya doğrulama başarısızsa bölümlü
  deterministik metne düşülür; `narration_ai` ve `narration_source` bayrakları şablona
  geçer, rapor yine tam çıkar. Bkz. [[concepts/deterministik-fallback]].
- **Narration'a yalnız facts:** `narrate` yalnızca `_facts_*`'in ürettiği gerçek sayı
  sözlüğünü alır; ham `ctx` verilmez.
- **None facts atılır:** her builder `{k: v for ... if v is not None}` ile eksik alanları
  eler.
- **Autoescape açık:** `select_autoescape(["html", "xml"])`.
- **Bilinmeyen kind → ValueError:** `kind not in REPORT_TITLES` ise hata fırlatılır.

## Öne çıkan entity'ler

- `render(...)` — ana giriş; HTML string üretir.
- `facts_for(kind, ctx)` — kind'e uygun facts sözlüğü.
- `_facts_route`, `_facts_batch`, `_facts_pricing`, `_facts_claim`, `_facts_simulate`,
  `_facts_segment`, `_facts_backtest`, `_facts_executive`, `_facts_compare` — 9 builder.
- `_FACTS_BUILDERS`, `REPORT_TITLES`, `_env`, `_g`, `_round`.

## Gotcha / dikkat

- **Her render yeni Environment:** `_env()` her çağrıda yeni Jinja2 ortamı kurar
  (şablon önbelleği yok).
- **Facts builder ctx anahtarına sıkı bağlı:** `_g`/`.get(...)` sessizce `None` döner;
  `ctx` şeması değişirse ilgili fact **sessizce düşer** (hata değil), rapor eksik/boş
  narration ile çıkar.

## Kaynaklar

- [[sources/code/product-reports]] — bu sayfanın kaynağı (`raw/code/product-reports.py`).

## İlgili

- [[concepts/sunucu-tarafi-yeniden-hesaplama]] · [[concepts/deterministik-fallback]] · [[concepts/bolumlu-anlati]]
- [[decisions/narration-sayi-uretmez]]
- [[sources/code/product-narrate]] · [[sources/code/api-main]]
