---
title: product/report.py — haftalık belediye brifingi (HTML)
category: source
tags: [product, rapor, jinja2, html, narration, backtest, deterministik]
source: raw/code/product-report.py
date: 2026-07-18
status: active
---

# product/report.py — haftalık belediye brifingi (HTML)

## TL;DR

Haftalık belediye güvenlik brifingini **jinja2 HTML** olarak üretir (weasyprint/PDF
DEĞİL). `priority.top_priorities` yükünü şablona işler; `reports/backtest.json`
agregatından model-vs-hotspot satırlarını (varsa) ekler; brifingteki **GERÇEK** sayılardan
`narrate` katmanıyla doğal dil özeti üretir (yalnız gerçek değerler facts'e girer, yeni
sayı üretilmez, LLM kapalıysa özet gizlenir). Çıktı **deterministik artifact**tır:
`generated_at=None` verilerek duvar-saati damgası HTML'e yazılmaz.

## Ana sorumluluklar

- **Backtest satırları:** `_backtest_rows` `reports/backtest.json`'ın `aggregate`
  bölümünden model + hotspot metriklerini (isabet oranı, kaza yakalama %, KSI yakalama %,
  rastgeleye göre kaldıraç) etiketli satırlara çevirir; dosya/veri yoksa `None`.
- **Narration:** `_narration` Top-N yükünden GERÇEK sayıları bir `facts` sözlüğüne toplar
  (segment sayısı, en riskli segment kimliği/skoru/KSI/365g kaza, emerging aday sayısı,
  sıralama ölçütü, baskın faktör, backtest kaza yakalama) ve `narrate_mod.narrate("report",
  facts, cfg, detail=True)` çağırır.
- **Render:** `render_report` şablonu (`weekly_report.html.j2`) doldurur, emerging alt
  kümesini süzer, HTML'i `out_path`'e yazar.
- **Uçtan uca:** `build_weekly_report` servisleri yükler, referans anı hesaplar, Top-20'yi
  işler ve `reports/briefing_<week_start>.html` üretir.

## Tasarım ve kararlar

- **HTML, PDF değil:** weasyprint'in sistem bağımlılıkları (pango/cairo) demo kurulumunu
  ağırlaştırdığından bağımsız (standalone) HTML tercih edildi; her tarayıcıda açılır ve
  yazdırılabilir (tercih README'de belgeli).
- **Deterministik artifact:** `generated_at=None` — duvar-saati damgası çıktıya girmez;
  aynı girdi aynı HTML'i üretir (yeniden üretilebilirlik). Bkz.
  [[concepts/sunucu-tarafi-yeniden-hesaplama]].
- **Narration yalnız gerçek sayılardan + varsayılan kapalı:** `_narration` sadece rapordaki
  gerçek değerleri facts'e koyar; narrate katmanı yeni sayı üretemez ve LLM kapalıysa `None`
  döner (şablon özet kutusunu gizler). `narration_ai = narration is not None`. Bkz.
  [[decisions/narration-varsayilan-kapali]] · [[concepts/bolumlu-anlati]].
- **Replay penceresi (dürüst geçmiş):** `week_start` verilmezse `cfg.date_end`'ten veri
  penceresindeki son tam haftanın pazartesisi seçilir; referans an hafta ortası akşam
  zirvesidir (Çarşamba 18:00 America/Los_Angeles → UTC).
- **Backtest opsiyonel:** Dosya yoksa ya da agregat boşsa rapor backtest bölümü olmadan
  üretilir (`None`). Bkz. [[entities/backtest-json]].

## Öne çıkan entity'ler

- `render_report(payload, week_start, cfg, out_path)` — HTML üretir, dosyaya yazar, `Path`
  döner.
- `build_weekly_report(week_start=None, cfg=None)` — uçtan uca; `RiskService` + `KsiService`
  yükler, `priority.top_priorities(..., n=20)` işler.
- `_backtest_rows()` — model-vs-hotspot satırları veya `None`.
- `_narration(items, emerging, backtest, payload, cfg)` — narration metni veya `None`.
- `_fmt(value, digits)` — sayı → hücre metni (`None` → em-dash "—").
- `_TEMPLATES` · `REPORTS_DIR` — şablon ve çıktı dizini yolları.

## Gotcha / dikkat

- **`generated_at=None` bilinçli:** Şablona zaman damgası geçirmek deterministikliği bozar;
  değiştirilmemeli.
- **Narration `None` = kutu gizli:** LLM kapalı/erişilemezse özet üretilmez; şablon
  `narration_ai` bayrağıyla kutuyu gizler — narration'ın varlığını varsayma.
- **`lift_vs_random` digit özel durumu:** `_backtest_rows`'ta digit seçimi `key ==
  "lift_vs_random"` kontrol eder; ancak label anahtarı `lift_vs_random_pooled`'dır — bu
  koşul pooled anahtarla eşleşmez, dolayısıyla kaldıraç satırı 1 haneyle biçimlenir
  (dikkat: potansiyel isim uyumsuzluğu).
- **REPORTS_DIR proje köküne göreli:** `parents[3]` ile hesaplanır; modül taşınırsa yol
  bozulur.

## Kaynaklar

- [[sources/code/product-report]] — bu sayfanın kaynağı (`raw/code/product-report.py`).

## İlgili

- [[sources/code/product-priority]] · [[sources/code/product-narrate]] · [[sources/code/product-reports]] · [[entities/backtest-json]]
- [[concepts/sunucu-tarafi-yeniden-hesaplama]] · [[decisions/narration-varsayilan-kapali]] · [[concepts/bolumlu-anlati]]
