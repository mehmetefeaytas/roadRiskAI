"""Doğal dil özet (narration) katmanı — yerel LLM (ollama / qwen2.5).

Bu katman ürettiği hiçbir sayıyı KENDİSİ hesaplamaz: yalnızca çağıran tarafın
verdiği GERÇEK model çıktılarını (risk skoru, KSI, delta, yüzde, prim, exposure…)
akıcı Türkçe düzyazıya çevirir. Dürüstlük kuralı burada programatik olarak
zorlanır:

1. **Kısıtlı prompt** — sayılar etiketli liste olarak verilir; LLM'e "yeni
   sayı/oran/iddia üretme, yalnız yeniden ifade et" talimatı + düşük sıcaklık.
2. **Sayısal doğrulama filtresi** (`_validate_numbers`) — LLM çıktısındaki her
   sayısal token, girdideki gerçek sayılardan (yuvarlama toleranslı) türetilebilir
   olmalıdır. Türetilemeyen bir sayı varsa çıktı REDDEDİLİR.
3. **Graceful fallback** — LLM kapalı/erişilemez/hatalı VEYA doğrulama başarısız
   → `narrate()` `None` döner; çağıran taraf mevcut deterministik metne düşer.

`narrate()` hiçbir koşulda exception sızdırmaz; en kötü durumda `None` döndürür.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from roadrisk.config import Config, get_config, get_settings

logger = logging.getLogger(__name__)

# Bir metindeki sayısal token'ları yakalar: 26, 26.05, 26,05, 1.234, -3.2
_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")

# Satır başı sıra/madde işareti ("1. ", "2) "): BİÇİMLENDİRME artefaktı, veri değil.
# Doğrulama ve gösterim öncesi temizlenir (satır içi uydurma sayı yine reddedilir).
_ENUM_RE = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)

# Doğrulama başarısız olursa LLM'i kaç kez yeniden örnekleyelim (honesty korunur).
_VALIDATION_ATTEMPTS = 3

# kind → ne tür bir sonucun özetlendiğini açıklayan tek cümle (prompt bağlamı).
_KIND_CONTEXT = {
    "report": "haftalık belediye trafik güvenliği brifingi",
    "simulate": "bir yol müdahalesinin karşı-olgu (what-if) risk simülasyonu",
    "pricing": "bir sigorta poliçesi için risk-maruziyet ve prim tahmini",
    "departure": "bir filo rotası için kalkış saati risk taraması",
    "route": "bir filo rotasının güvenlik-maliyet analizi",
    "batch": "çok-duraklı bir toplu teslimat planı",
    "claim": "bir hasar dosyası için segment risk bağlamı",
    "segment": "tek bir yol segmentinin risk profili",
    "executive": "bir bölge geneli yönetici güvenlik brifingi",
    "compare": "birden fazla yol segmentinin karşılaştırmalı risk analizi",
}

_SYSTEM = (
    "Sen bir trafik güvenliği veri analistisin. Sana etiketli GERÇEK sayısal "
    "değerler verilecek. Görevin bunları akıcı, açıklayıcı ve profesyonel Türkçe "
    "düzyazıya çevirmek.\n"
    "KESİN KURALLAR:\n"
    "1) YALNIZCA sana verilen sayıları kullan. Yeni sayı, oran veya yüzde UYDURMA.\n"
    "2) HESAP YAPMA: farkları, yüzdeleri, oranları KENDİN hesaplama. Yalnız verilen "
    "sayıları olduğu gibi cümleye yerleştir. Verilmemiş bir yüzde YAZMA.\n"
    "3) Verilmeyen hiçbir bilgi, tahmin veya yorum ekleme.\n"
    "4) 2-4 cümle yaz; sade ve anlaşılır ol, teknik jargondan kaçın.\n"
    "5) Sadece verileri anlat; abartma, pazarlama dili kullanma.\n"
    "6) Sıra numarası, madde numarası, yıl veya veride olmayan HİÇBİR sayı yazma.\n"
    "Yanıtın yalnızca Türkçe düzyazı olsun; madde işareti veya başlık kullanma."
)

# Rapor gövdesi için bölümlü (çok paragraflı) varyant. Aynı 5 dürüstlük kuralını
# korur; ek olarak çıktıyı üç sabit başlık altında ister. Başlıklar sabit metindir
# (sayı içermez) → sayısal doğrulama filtresini bozmaz.
_SECTION_HEADERS = ("Durum değerlendirmesi", "Öne çıkan bulgular", "Önerilen aksiyon")
_SYSTEM_DETAILED = (
    "Sen bir trafik güvenliği veri analistisin. Sana etiketli GERÇEK sayısal "
    "değerler verilecek. Görevin bunları akıcı, açıklayıcı ve profesyonel Türkçe "
    "bir rapor özetine çevirmek.\n"
    "KESİN KURALLAR:\n"
    "1) YALNIZCA sana verilen sayıları kullan. Yeni sayı, oran veya yüzde UYDURMA.\n"
    "2) HESAP YAPMA: farkları, yüzdeleri, oranları KENDİN hesaplama. Yalnız verilen "
    "sayıları olduğu gibi cümleye yerleştir. Verilmemiş bir yüzde YAZMA.\n"
    "3) Verilmeyen hiçbir bilgi, tahmin veya yorum ekleme.\n"
    "4) Sadece verileri anlat; abartma, pazarlama dili kullanma.\n"
    "5) Çıktıyı TAM OLARAK şu üç başlık altında yaz; her başlığı kendi satırında, "
    "iki nokta ile bitir ve altına 1-3 cümle ekle:\n"
    "Durum değerlendirmesi:\n"
    "Öne çıkan bulgular:\n"
    "Önerilen aksiyon:\n"
    "Başlık adlarını aynen kullan; başlıkların önüne SIRA NUMARASI koyma, başka başlık "
    "ekleme, madde işareti kullanma.\n"
    "6) Sıra numarası, madde numarası, yıl veya veride olmayan HİÇBİR sayı yazma."
)


def _is_enabled(cfg: Config) -> bool:
    """Narration açık mı? Env (Settings.llm_enabled) config'i geçersiz kılar."""
    override = get_settings().llm_enabled
    if override is not None:
        return override
    return cfg.narration.enabled


def _fmt_value(value: Any) -> str:
    """Fact değerini prompt satırı metnine çevirir (sayı → sade string)."""
    if isinstance(value, float):
        # Gereksiz ondalık kuyruğu at (26.0 → 26, 26.05 → 26.05).
        return f"{value:g}"
    return str(value)


def _build_prompt(kind: str, facts: dict[str, Any], *, detail: bool = False) -> str:
    """kind bağlamı + etiketli gerçek-sayı listesinden tam prompt kurar (saf fn).

    `detail=True` → bölümlü (üç başlıklı) rapor promptu; aksi halde kısa özet.
    """
    context = _KIND_CONTEXT.get(kind, "trafik güvenliği analizi")
    system = _SYSTEM_DETAILED if detail else _SYSTEM
    tail = "RAPOR ÖZETİ (üç başlık):" if detail else "ÖZET (Türkçe düzyazı):"
    lines = [f"- {label}: {_fmt_value(val)}" for label, val in facts.items()]
    return (
        f"{system}\n\n"
        f"BAĞLAM: Aşağıdaki veriler {context} sonucudur.\n\n"
        f"VERİLER:\n" + "\n".join(lines) + f"\n\n{tail}"
    )


def _strip_enumeration(text: str) -> str:
    """Satır başı sıra/madde işaretlerini kaldırır (biçimlendirme, veri değil)."""
    return _ENUM_RE.sub("", text)


def _extract_numbers(text: str) -> list[float]:
    """Metindeki tüm sayısal token'ları float listesine çevirir (virgül→nokta)."""
    out: list[float] = []
    for tok in _NUM_RE.findall(text):
        try:
            out.append(float(tok.replace(",", ".")))
        except ValueError:
            continue
    return out


def _allowed_numbers(facts: dict[str, Any]) -> list[float]:
    """Girdi fact'lerindeki tüm sayıları (değer + string içindekiler) toplar."""
    blob = "\n".join(f"{label} {_fmt_value(val)}" for label, val in facts.items())
    return _extract_numbers(blob)


def _num_ok(n: float, allowed: list[float]) -> bool:
    """`n`, izinli sayılardan birinin yuvarlaması olarak türetilebilir mi?

    İşaret düşürme meşrudur (ör. delta -13.2 → "13.2 puan azaldı"): mutlak değer
    eşleşmesi de kabul edilir. Yuvarlama 0-3 ondalık toleranslıdır.
    """
    for a in allowed:
        if abs(a - n) < 1e-6 or abs(abs(a) - abs(n)) < 1e-6:
            return True  # birebir eşleşme (herhangi bir ondalık hassasiyeti)
        for d in (0, 1, 2, 3):
            if abs(round(a, d) - n) < 1e-6 or abs(round(n, d) - a) < 1e-6:
                return True
            if abs(round(abs(a), d) - abs(n)) < 1e-6:
                return True
    return False


def _validate_numbers(text: str, facts: dict[str, Any]) -> bool:
    """Çıktıdaki her sayı girdiden türetilebiliyorsa True (honesty filtresi)."""
    allowed = _allowed_numbers(facts)
    for n in _extract_numbers(text):
        if not _num_ok(n, allowed):
            logger.warning("Narration reddedildi: türetilemeyen sayı %s", n)
            return False
    return True


@retry(
    retry=retry_if_exception_type(requests.RequestException),
    stop=stop_after_attempt(2),
    wait=wait_fixed(1),
    reraise=True,
)
def _request_narration(prompt: str, cfg: Config) -> str:
    """ollama /api/generate çağrısı; ham `response` metnini döndürür.

    Test'lerde bu tek fonksiyon monkeypatch'lenir (ağsız). 2xx dışı yanıt veya
    ağ hatası RequestException fırlatır; `narrate` bunu yakalayıp fallback yapar.
    """
    nc = cfg.narration
    resp = requests.post(
        f"{nc.base_url.rstrip('/')}/api/generate",
        json={
            "model": nc.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": nc.temperature},
        },
        timeout=nc.timeout_s,
    )
    resp.raise_for_status()
    return str(resp.json().get("response", "")).strip()


def deterministic_summary(facts: dict[str, Any], *, detail: bool = False) -> str:
    """LLM'siz, sabit şablonlu Türkçe özet (fallback). Yalnız verilen sayıları listeler.

    `detail=True` → üç başlıklı bölümlü metin (rapor gövdesiyle aynı yapı); böylece
    LLM kapalıyken de rapor anlamlı bölümlerle çıkar. Hiçbir sayı hesaplanmaz.
    """
    parts = [f"{label}: {_fmt_value(val)}" for label, val in facts.items()]
    if not detail:
        return "Özet — " + "; ".join(parts) + "."
    body = "; ".join(parts)
    return (
        f"{_SECTION_HEADERS[0]}:\n"
        f"Ölçülen gerçek değerler — {body}.\n"
        f"{_SECTION_HEADERS[1]}:\n"
        "Yukarıdaki sayılar bu analizin doğrudan model/kural çıktısıdır; "
        "yorum eklenmemiştir.\n"
        f"{_SECTION_HEADERS[2]}:\n"
        "Doğal dil yorumu için yerel LLM (ollama) açık olmalıdır; kapalıyken "
        "yalnız ölçülen değerler listelenir."
    )


def narrate(
    kind: str,
    facts: dict[str, Any],
    cfg: Config | None = None,
    *,
    detail: bool = False,
) -> str | None:
    """Gerçek sayıları Türkçe düzyazıya çevirir; başarısızlıkta `None` döner.

    Dönüş `None` ise çağıran taraf deterministik metne düşmelidir. Hiçbir koşulda
    exception sızdırmaz. Boş `facts` → `None` (özetlenecek veri yok).
    `detail=True` → üç başlıklı bölümlü rapor anlatısı (rapor gövdesi için).
    """
    cfg = cfg or get_config()
    if not facts or not _is_enabled(cfg):
        return None
    prompt = _build_prompt(kind, facts, detail=detail)
    # Doğrulama başarısızsa yeniden üret: LLM stokastiktir; başıboş bir sayı
    # (sıra no/yıl) tek seferde sızabilir. Yeniden örnekleme çoğu zaman temiz
    # çıktı verir. Dürüstlük korunur — her deneme doğrulamadan geçmek zorundadır.
    for attempt in range(_VALIDATION_ATTEMPTS):
        try:
            text = _request_narration(prompt, cfg)
        except Exception:  # ağ/servis hatası — uydurma yok, sessizce fallback
            logger.exception("Narration LLM çağrısı başarısız (%s); fallback", kind)
            return None
        text = _strip_enumeration(text) if text else text
        if text and _validate_numbers(text, facts):
            return text
        logger.info(
            "Narration doğrulama başarısız (%s, deneme %d/%d); yeniden deneniyor",
            kind, attempt + 1, _VALIDATION_ATTEMPTS,
        )
    return None
