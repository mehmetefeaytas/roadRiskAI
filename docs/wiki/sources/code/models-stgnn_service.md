---
title: models/stgnn_service.py — STGNN Serving (Günlük Risk Gridi)
category: source
tags: [stgnn, serving, checkpoint, grid-cache, yuzdelik, faz4]
source: raw/code/models-stgnn_service.py
date: 2026-07-18
status: active
---

# models/stgnn_service.py — STGNN Serving Katmanı

## TL;DR
Kaydedilmiş STGNN checkpoint'inden günlük risk gridi servis eder. Başlangıçta ilçe (veya tüm ağ) ST veri seti kurulur, checkpoint istatistikleriyle normalize edilir, model bir kez çalıştırılır → `[T_gün, N]` risk gridi önbelleğe alınır. STGNN'in nadir-olay olasılıkları görünür olsun diye grid **yüzdelik (percentile)** ile 0-100 GÖRELİ risk indeksine ölçeklenir (`rankdata`). `score(t)` anlık lookup yapar. Grid, npz cache'e (`mtime` ile eşlenir) yazılır — tüm-ağ çıkarımı ~50 s sürdüğünden checkpoint değişmedikçe hazır grid okunur. KAPSAM: merkez koridor VEYA tüm ağ, GÜNLÜK (CatBoost: tüm ağ, saatlik).

## Ana sorumluluklar
- **Servis kurulumu (`STGNNService.load`):** Checkpoint yükler; kapsamı checkpoint'ten okur (`district=None` → tüm ağ, dict → bbox); npz grid cache'i `ckpt_mtime` ile doğrular; taze değilse ST veri setini kurar, normalize eder, parçalı çıkarım yapar, gridi yüzdeliğe çevirip cache'ler. Checkpoint yoksa `None` döner.
- **Parçalı çıkarım:** Tüm-ağ (27k segment × 911 gün) GRU'su tek geçişte ~10+ GB ister; 128 günlük parçalar + taşınan gizli durum (`h`) ile bellek sınırlı kalır, çıktı BİREBİR aynıdır (GRU ardışıktır).
- **Anlık skor (`score`):** t'nin yerel gününü bulur (aralık dışında en yakın uca kelepçelenir); o günün grid satırını `segment_id`, `risk_score` (0-100), `prob` (risk/100) olarak döner.
- **Kapsam (`covered`):** STGNN'in kapsadığı segment_id kümesini döner (API'nin CatBoost'a düşürme kararında kullanılır).

## Tasarım ve kararlar
- **Yüzdelik → GÖRELİ 0-100:** `rankdata(probs, method="average") / size × 100` — nadir mutlak olasılıklar görünür olsun; kalibre olasılık değil, GÖRELİ indekstir (etiketli).
- **npz grid cache (güvenli seri hâli):** Cache yalnız sayısal/unicode dizileri saklar (keyfi Python nesnesi değil); `ckpt_mtime` eşleşmesi checkpoint değişince otomatik yeniden hesaplama tetikler. Bkz. [[concepts/replay-vs-forecast]].
- **Graceful degradation:** Checkpoint yoksa / segment sırası uyuşmuyorsa servis kapanır (`None`), API CatBoost'a düşer. Bkz. [[concepts/graceful-degradation]].
- **Anahtar eşleme:** Colab tüm-ağ checkpoint'i katmanları `g1/g2` adlandırır; yerel sınıf `gcn1/gcn2` — yüklemede anahtarlar eşlenir (mimari birebir aynı).
- **Aralık-dışı kelepçe:** İstenen gün veri penceresi dışındaysa en yakın uç güne düşülür (forecast değil, replay).

## Öne çıkan entity'ler
- [[entities/stgnn-service]] — `STGNNService` dataclass; `risk_grid`, `date_index`, `scope`, `load`/`score`/`covered`.
- [[entities/adjacency]] — `build_st_dataset` ile edge_index kurulur (stgnn modülünden).
- [[entities/model-artefaktlari]] — `stgnn_weights.pt` + `.grid.npz` cache.
- [[entities/config-nesnesi]] — veri penceresi ve yol yapılandırması.

## Gotcha / dikkat
- `torch.load(..., weights_only=False)` kullanılır — checkpoint güvenilir bir kaynaktan gelmelidir; grid cache ise yalnız dizi saklayan güvenli npz'dir.
- Segment sırası checkpoint ile birebir eşleşmezse servis kapanır — sessiz yanlış eşleme yerine güvenli kapatma.
- Grid cache `ckpt_mtime`'a bağlıdır; checkpoint'in içeriği aynı kalıp mtime değişirse (dokunma) gereksiz yeniden hesaplama olur.
- `prob = risk/100.0` GÖRELİ yüzdelikten türetilir, kalibre olasılık DEĞİLDİR — API bunu mutlak P(kaza) sanmamalı.
- Kapsam ve çözünürlük CatBoost'tan farklı (koridor/günlük vs. tüm-ağ/saatlik); arayüzde etiketlenmeli.

## Kaynaklar
- Kaynak kod: `raw/code/models-stgnn_service.py` → `src/roadrisk/models/stgnn_service.py`

## İlgili
- [[sources/code/models-stgnn]]
- [[sources/code/api-main]]
- [[concepts/graceful-degradation]]
- [[concepts/replay-vs-forecast]]
