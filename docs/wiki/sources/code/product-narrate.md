---
title: product/narrate.py — Doğal dil anlatı katmanı (yerel LLM)
category: source
tags: [narration, llm, ollama, qwen, durustluk, sayi-dogrulama, fallback]
source: raw/code/product-narrate.py
date: 2026-07-18
status: active
---

# product/narrate.py — Doğal dil anlatı katmanı (yerel LLM)

## TL;DR

Yerel LLM (ollama / qwen2.5) çağıranın verdiği **GERÇEK** sayıları akıcı Türkçe
düzyazıya çevirir. Merkez ilke dürüstlüktür: **LLM sayı HESAPLAMAZ, yalnız yeniden
ifade eder**. Her sayısal token programatik olarak girdideki gerçek sayılara karşı
doğrulanır (`_validate_numbers`); doğrulama başarısız olursa çıktı reddedilir ve
3 kez yeniden örneklenir, yine olmazsa `None` döner (çağıran deterministik metne düşer).
`narrate()` hiçbir koşulda exception sızdırmaz.

## Ana sorumluluklar

- **Prompt kurma:** `_build_prompt` kind bağlamı + etiketli gerçek-sayı listesinden
  saf prompt üretir; `detail=True` ise üç sabit başlıklı (bölümlü) rapor promptu.
- **LLM çağrısı:** `_request_narration` ollama `/api/generate`'e POST atar; testlerde
  monkeypatch'lenen tek nokta; `@retry` ile ağ hatasında 2 deneme.
- **Sayısal doğrulama:** `_validate_numbers` çıktıdaki her sayının girdiden
  türetilebilirliğini kontrol eder; `_num_ok` yuvarlama (0-3 ondalık) ve işaret
  toleransı uygular.
- **Anlatı üretimi:** `narrate` doğrulama döngüsünü (`_VALIDATION_ATTEMPTS = 3`)
  yürütür; boş facts veya kapalı narration → `None`.
- **Deterministik yedek:** `deterministic_summary` LLM'siz sabit şablonlu özet
  (`detail=True` ile aynı üç başlık yapısı), hiçbir sayı hesaplamaz.

## Tasarım ve kararlar

- **LLM sayı üretmez, yalnız yeniden ifade eder:** `_SYSTEM` / `_SYSTEM_DETAILED`
  promptları "hesap yapma, yeni sayı/oran/yüzde uydurma, sıra no/yıl yazma" kurallarını
  dayatır; düşük sıcaklık (`temperature=0.2`). Bkz. [[decisions/narration-sayi-uretmez]].
- **Türetilemeyen sayıda tüm çıktı reddedilir:** tek başıboş sayı (sıra no/yıl) çıktının
  tamamını geçersizler; yeniden örnekle → yine olmazsa `None`.
- **Hata → None (no-throw):** ağ/servis hatası veya doğrulama başarısızlığı sessizce
  fallback tetikler. Bkz. [[concepts/deterministik-fallback]].
- **Sabit başlıklar sayı içermez:** `_SECTION_HEADERS` (Durum değerlendirmesi / Öne
  çıkan bulgular / Önerilen aksiyon) sayısal doğrulama filtresini bozmaz.
- **Env config'i override eder:** `_is_enabled` `Settings.llm_enabled` (env) `None`
  değilse config'i geçersiz kılar; aksi halde `cfg.narration.enabled`. Varsayılan kapalı.
  Bkz. [[decisions/narration-varsayilan-kapali]].
- **Abs eşleşme meşru:** delta işaret düşürme (ör. -13.2 → "13.2 puan azaldı") kabul
  edilir.

## Öne çıkan entity'ler

- `narrate(kind, facts, cfg, *, detail)` — ana giriş; `str | None`.
- `deterministic_summary(facts, *, detail)` — LLM'siz yedek metin.
- `_build_prompt`, `_request_narration` (ollama `/api/generate`, `@retry`, tek monkeypatch
  noktası).
- `_validate_numbers`, `_num_ok` (yuvarlama/işaret toleransı), `_extract_numbers`,
  `_allowed_numbers`.
- `_strip_enumeration` (`_ENUM_RE` ile satır başı sıra/madde işaretini temizler).
- Sabitler: `_SYSTEM`, `_SYSTEM_DETAILED`, `_SECTION_HEADERS`, `_KIND_CONTEXT` (10 kind),
  `_VALIDATION_ATTEMPTS = 3`, `_NUM_RE`.

## Gotcha / dikkat

- **qwen stokastik/kalitesiz:** başıboş sıra numarası/yıl ekleyebilir; yeniden örnekleme
  bunu telafi etmek içindir. Bkz. [[sorunlar/qwen-stokastik-kalite]].
- **Doğrulama sayı-tabanlı, semantik değil:** LLM sayıları doğru sayılarla ama yanlış
  bağlamda kullanırsa filtre yakalayamaz.
- **`_num_ok` yanlış-pozitif riski:** geniş yuvarlama/işaret toleransı türetilemeyen bir
  sayıyı meşru sayabilir. Bkz. [[sorunlar/num-ok-yanlis-pozitif]].
- **Ağ hatasında yeniden örnekleme YOK:** `_request_narration` exception fırlatırsa
  `narrate` ilk `except`'te doğrudan `None` döner (doğrulama döngüsü çalışmaz); yeniden
  örnekleme yalnız doğrulama başarısızlığında olur.

## Kaynaklar

- [[sources/code/product-narrate]] — bu sayfanın kaynağı (`raw/code/product-narrate.py`).

## İlgili

- [[entities/ollama-qwen]] · [[entities/config-nesnesi]]
- [[concepts/sayi-dogrulama-filtresi]] · [[concepts/deterministik-fallback]] · [[concepts/bolumlu-anlati]]
- [[decisions/narration-sayi-uretmez]] · [[decisions/narration-varsayilan-kapali]]
- [[sorunlar/num-ok-yanlis-pozitif]] · [[sorunlar/qwen-stokastik-kalite]]
- [[sources/code/product-reports]] · [[sources/code/api-main]]
