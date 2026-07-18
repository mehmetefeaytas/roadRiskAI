---
title: models/ksi.py — KSI Şiddet-Ağırlıklı Öncelik Modeli
category: source
tags: [model, catboost, tweedie, ksi, onceliklendirme, yuzdelik]
source: raw/code/models-ksi.py
date: 2026-07-18
status: active
---

# models/ksi.py — KSI Şiddet-Ağırlıklı Öncelik Modeli

## TL;DR
Belediye önceliklendirmesi için, kazaları şiddetine göre ağırlıklandıran (`ksi_weighted`; fatal=10, injury=5, pdo=1 — `config.severity_weights`) Vision Zero mantıklı bir öncelik modeli. Çekirdek bir CatBoost **Tweedie regresörüdür** (`Tweedie:variance_power=1.5`), çünkü hedef sıfır-şişkin ve sağa çarpıktır. Servis edilen skor, ham tahminin eğitim dağılımı içindeki **yüzdelik sırasıdır** (0-100, `searchsorted`) — kalibre olasılık DEĞİLDİR ve GÖRELİ "KSI öncelik skoru" diye etiketlenir. Harita/rota kalibre P(kaza) modelinde kalır; priority + backtest bu skoru kullanır.

## Ana sorumluluklar
- **Eğitim + değerlendirme (`train_ksi`):** `baseline.temporal_split` ile zamansal holdout üzerinde eğitir; dürüst metrikler üretir: Spearman sıra korelasyonu, PR-AUC (ksi>0 ikili indirgemesiyle), KSI-yakalama@top%10 (skorca ilk %10 satırın test KSI kütlesindeki payı).
- **Final model + yüzdelik referansı:** Tüm veriyle final model eğitilir; final tahmin dağılımının sıralanmış hâli (`ref = np.sort(pred_all)`) meta'ya alt-örneklenerek (`ref[::max(1, len(ref)//2000)]`) yazılır — serving yüzdeliğinin referansıdır.
- **Servis (`KsiService`):** `(segment_ids, t)` için t anındaki 0-100 GÖRELİ yüzdelik skoru üretir; `overrides` ile karşı-olgu (what-if) skorlaması yapar; `score_all` tüm segmentleri skorlar.
- **Artefakt yönetimi:** Model `catboost_ksi.cbm`, meta `ksi_meta.json` dosyalarına yazılır; `KsiService.load` artefakt yoksa `None` döner (servis kapalı).

## Tasarım ve kararlar
- **Tweedie regresörü:** Sıfır-şişkin, sağa çarpık `ksi_weighted` hedefine uygun kayıp fonksiyonu (`variance_power=1.5`).
- **Yüzdelik skor, kalibre olasılık değil:** Skor = tahminin eğitim dağılımındaki yüzdelik sırası (0-100), GÖRELİ önceliktir; API/UI'da öyle etiketlenir. Bkz. [[concepts/top-n-yakalama]].
- **KSI modeli risk modeline ortogonaldir:** Kalibre P(kaza) harita/rotada kalır; KSI yalnız önceliklendirmede kullanılır. Bkz. [[decisions/suc-modeli-ortogonal|ortogonal katman deseni]].
- **Zamansal holdout ile dürüst değerlendirme:** Metrikler test diliminde ölçülür, uydurulmaz. Bkz. [[concepts/zamansal-holdout]].
- **Karşı-olgu skorlama:** `KsiService.score`, `RiskService` ile aynı `_feature_frame(..., overrides)` yolunu paylaşır (what-if senaryoları). Bkz. [[concepts/karsi-olgu-simulasyon]].

## Öne çıkan entity'ler
- [[entities/ksi-service]] — `KsiService`; `searchsorted` ile yüzdelik eşleme, override paylaşımı, `score` / `score_all`.
- [[entities/catboost]] — Tweedie kaybıyla `CatBoostRegressor` çekirdek.
- [[entities/risk-service]] — özellik-çerçevesi (`_feature_frame`) ve segment listesi paylaşılır.
- [[entities/config-nesnesi]] — `severity_weights`, model hiperparametreleri (`iterations`, `depth`, `learning_rate`), `random_seed`.
- [[entities/model-artefaktlari]] — `catboost_ksi.cbm`, `ksi_meta.json`.

## Gotcha / dikkat
- Skor mutlak KSI/olay sayısı DEĞİL, GÖRELİ yüzdeliktir; UI/rapor bunu mutlak sayı sanmamalı.
- Yüzdelik referansı (`percentile_ref`) alt-örneklenmiş (~2000 nokta) olduğundan, `searchsorted` çözünürlüğü bu örnekle sınırlıdır.
- `train_ksi` tabloda `ksi_weighted` yoksa hata verir — önce `make features` (WP4 sonrası tablo) gerekir.
- KsiService `risk_svc`'nin özellik-çerçevesine bağımlıdır; döngüsel import'u önlemek için tip anotasyonu bilinçli olarak gevşek (`# noqa: ANN001`).

## Artefaktlar
- `catboost_ksi.cbm` — eğitilmiş Tweedie modeli
- `ksi_meta.json` — features, cat_features, target, metrics, `percentile_ref`, not

## Kaynaklar
- Kaynak kod: `raw/code/models-ksi.py` → `src/roadrisk/models/ksi.py`

## İlgili
- [[sources/code/models-baseline]]
- [[sources/code/models-predict]]
- [[sources/code/product-priority]]
- [[concepts/karsi-olgu-simulasyon]]
- [[concepts/zamansal-holdout]]
- [[concepts/top-n-yakalama]]
