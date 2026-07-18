---
title: models/uncertainty.py — Skor-Binli Belirsizlik Bantları
category: source
tags: [belirsizlik, kalibrasyon, konformal, mondrian, bootstrap, kapsam]
source: raw/code/models-uncertainty.py
date: 2026-07-18
status: active
---

# models/uncertainty.py — Skor-Binli (Mondrian) Belirsizlik Bantları

## TL;DR
Her servis edilen risk skoruna bir `[lo, hi]` bandı ekler: "bu skor bandındaki segment-saatlerin GERÇEK olay oranı yüksek olasılıkla bu aralıktadır". Klasik satır-başı split-conformal, İKİLİ (0/1) hedefte dejenere-geniş ([~0,~100]) aralıklar ürettiğinden burada **MONDRIAN (skor-binli)** yaklaşım kullanılır: kalibrasyon kümesi skor binlerine bölünür, her bin için gözlenen pozitif oranın bootstrap kantil bandı hesaplanır ve o bindeki her skora aynı bant atanır. Ampirik kapsam, çağıranın hiç dokunulmamış üçüncü diliminde (`empirical_coverage`) ölçülür (~%90 hedef).

## Ana sorumluluklar
- **`UncertaintyBands` (dataclass):** bin kenarları (`edges`, 0-100), bin başına `lo`/`hi` skorlar, `alpha`, `n_cal`. `interval(risk_scores)` her skora bandı eşler; JSON serileştirme (`to_json`/`from_json`).
- **`fit_uncertainty` (2 aşamalı):** Girdi 60/40 karıştırılmış bölünür — (1) FIT: sabit-genişlik + birleştirilmiş binlerde bootstrap kantil bandı; (2) AYAR: bant yarı-genişliği tek skaler `w` ile ikili aramayla ayar diliminde bin-düzeyi kapsam hedefine (1-alpha) dek şişirilir.
- **`_merged_fixed_edges`:** Sabit-genişlik [0,100] kenarları üretir; az-örnekli binleri (< `min_n`) daha küçük komşusuyla birleştirir (kantil kenarların bimodal dağılımda çökmesine karşı v3 kök-neden düzeltmesi).
- **`empirical_coverage`:** Holdout üzerinde bin-düzeyi ampirik kapsam — her yeterince dolu binde gözlenen pozitif oran×100 bandın içinde mi diye bakar, kapsanan bin oranını döner.

## Tasarım ve kararlar
- **Mondrian, split-conformal değil:** İkili nadir-olay hedefinde |y−p| konformite skoru üst kantili ~(1−p)'ye şişer; skor-binli bootstrap bunu aşar. Bkz. [[concepts/belirsizlik-bandi]].
- **Bant "gerçek oran" aralığıdır, "hangi skor" değil:** UI'da öyle etiketlenir — skorun işaret ettiği gerçek olay oranı.
- **Sabit ızgara + birleştirme:** Kantil kenarlar bimodal skor dağılımında çöküyordu; sabit ızgara her binde ≥ `min_n` örnek garanti eder.
- **%30 ekstra pay:** Ayar diliminde tüm dolu binleri kapsayan en küçük `w` bulunur, sonra değerlendirme diliminin örnekleme gürültüsü için `w × 1.3` uygulanır (bantlar biraz geniş ama DÜRÜST kalır).
- **Kapsam dokunulmamış dilimde ölçülür:** Nihai ampirik kapsamı çağıran, üçüncü (fit/ayar dışı) dilimde ölçer. Bkz. [[concepts/izotonik-kalibrasyon]].

## Öne çıkan entity'ler
- [[entities/uncertainty-bands]] — `UncertaintyBands` dataclass; `interval`, `to_json`/`from_json`.
- [[entities/risk-calibrator]] — 0-100 risk skorunu üretir; bantlar bu skor üzerinden binlenir.
- [[entities/model-artefaktlari]] — `uncertainty.json` (varsayılan dosya adı `UNCERTAINTY_JSON`).

## Gotcha / dikkat
- `interval`, bandın skorun kendisini kapsamasını zorlar (`min(lo, scores)` / `max(hi, scores)`) — bin-içi tekdüzelik garantisi; UI'da "skor bandın dışında" görünmez.
- Çok küçük girdide ayar dilimi boş kalırsa ayar = fit dilimi olur (kapsam güvencesi zayıflar).
- `empirical_coverage` yeterince dolu bin yoksa `nan` döner; kapsam raporlaması bunu ele almalı.
- Bin sayısı azaldığında tek bir bin kaçırması kapsamı 1/n_bin düşürür; %30 pay bunu emmek içindir.

## Artefaktlar
- `uncertainty.json` — `edges`, `lo`, `hi`, `alpha`, `n_cal`

## Kaynaklar
- Kaynak kod: `raw/code/models-uncertainty.py` → `src/roadrisk/models/uncertainty.py`

## İlgili
- [[sources/code/models-baseline]]
- [[sources/code/models-predict]]
- [[concepts/belirsizlik-bandi]]
- [[concepts/izotonik-kalibrasyon]]
