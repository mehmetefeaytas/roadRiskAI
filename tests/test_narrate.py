"""Narration katmanı testleri — ağsız (monkeypatch); honesty filtresi odaklı.

qwen2.5/ollama'ya HİÇ ağ çağrısı yapılmaz: tek HTTP fonksiyonu (`_request_narration`)
monkeypatch'lenir. Odak: sayısal doğrulama filtresinin uydurma sayıyı reddetmesi ve
her başarısızlıkta deterministik metne düşülmesi.
"""

from __future__ import annotations

import pytest
import requests

from roadrisk.config import NarrationConfig, load_config
from roadrisk.product import narrate


def _cfg(enabled: bool = True):
    """narration.enabled ayarlı config (env override'ı etkisizleştirir)."""
    return load_config().model_copy(
        update={"narration": NarrationConfig(enabled=enabled)}
    )


@pytest.fixture(autouse=True)
def _no_env_override(monkeypatch):
    """Settings.llm_enabled env'den sızmasın — testler cfg'ye dayansın."""
    monkeypatch.setattr(
        narrate, "get_settings", lambda: type("S", (), {"llm_enabled": None})()
    )


# --- saf fonksiyonlar: sayısal doğrulama filtresi ---

def test_validate_temiz_metin_gecer() -> None:
    facts = {"segment": 20, "risk": 87.0}
    assert narrate._validate_numbers("20 segment, en riskli skor 87.", facts) is True


def test_validate_uydurma_sayi_reddedilir() -> None:
    facts = {"segment": 20, "risk": 87.0}
    # 500 girdide yok → reddedilmeli.
    assert narrate._validate_numbers("Bu yıl 500 kaza; risk 87.", facts) is False


def test_validate_yuvarlama_toleransli() -> None:
    facts = {"kaza yakalama": 26.05}
    # 26.05 → "26" olarak yuvarlanabilir.
    assert narrate._validate_numbers("Model %26 kaza yakaladı.", facts) is True


def test_validate_isaret_dusurme_kabul() -> None:
    facts = {"delta": -13.2}
    # -13.2 → "13.2 puan azaldı" (işaret düşer).
    assert narrate._validate_numbers("Risk 13.2 puan azaldı.", facts) is True


def test_validate_metinsiz_sayi_yoksa_gecer() -> None:
    assert narrate._validate_numbers("Risk belirgin biçimde düştü.", {"x": 5}) is True


def test_build_prompt_kurallari_ve_veriyi_icerir() -> None:
    p = narrate._build_prompt("report", {"segment sayısı": 20})
    assert "segment sayısı" in p and "20" in p
    assert "UYDURMA" in p  # honesty kuralı prompt'ta


def test_deterministik_ozet_yalniz_veriyi_listeler() -> None:
    out = narrate.deterministic_summary({"A": 5, "B": 3.2})
    assert "A: 5" in out and "B: 3.2" in out


# --- narrate() orkestrasyonu (monkeypatch'li) ---

def test_narrate_temiz_cikti_dondurulur(monkeypatch) -> None:
    monkeypatch.setattr(
        narrate, "_request_narration",
        lambda prompt, cfg: "20 segment tarandı; en riskli skor 87.",
    )
    out = narrate.narrate("report", {"segment": 20, "risk": 87}, _cfg(True))
    assert out is not None and "20 segment" in out


def test_narrate_halusinasyon_none_doner(monkeypatch) -> None:
    monkeypatch.setattr(
        narrate, "_request_narration",
        lambda prompt, cfg: "Geçen yıl 999 kaza yaşandı.",  # 999 girdide yok
    )
    assert narrate.narrate("report", {"segment": 20}, _cfg(True)) is None


def test_narrate_kapaliyken_istek_yapilmaz(monkeypatch) -> None:
    calls = {"n": 0}

    def _spy(prompt, cfg):
        calls["n"] += 1
        return "x"

    monkeypatch.setattr(narrate, "_request_narration", _spy)
    assert narrate.narrate("report", {"a": 1}, _cfg(False)) is None
    assert calls["n"] == 0


def test_narrate_ollama_kapali_none(monkeypatch) -> None:
    def _boom(prompt, cfg):
        raise requests.ConnectionError("ollama kapalı")

    monkeypatch.setattr(narrate, "_request_narration", _boom)
    assert narrate.narrate("report", {"a": 1}, _cfg(True)) is None


def test_narrate_bos_facts_none() -> None:
    assert narrate.narrate("report", {}, _cfg(True)) is None


# --- v6: bölümlü (detail) narration + enumeration temizliği + retry ---

def test_detail_prompt_uc_baslik_ister() -> None:
    p = narrate._build_prompt("executive", {"a": 1}, detail=True)
    assert "Durum değerlendirmesi:" in p
    assert "Öne çıkan bulgular:" in p
    assert "Önerilen aksiyon:" in p


def test_deterministik_ozet_detail_uc_baslik() -> None:
    out = narrate.deterministic_summary({"Model": 26.05}, detail=True)
    assert "Durum değerlendirmesi:" in out
    assert "Öne çıkan bulgular:" in out
    assert "Önerilen aksiyon:" in out
    assert "26.05" in out


def test_enumeration_strip_sira_no_kaldirir() -> None:
    txt = "1. Durum: 20 segment\n2) Öne: risk 87"
    out = narrate._strip_enumeration(txt)
    assert out.startswith("Durum")
    assert "Öne: risk 87" in out
    # Ondalık sayı satır başında değilse bozulmaz.
    assert narrate._strip_enumeration("Model 26.05 yakaladı") == "Model 26.05 yakaladı"


def test_num_ok_tam_esitlik_dort_ondalik() -> None:
    # 4 ondalıklı gerçek değer birebir yazılırsa geçmeli (yuvarlama kaçırmasın).
    assert narrate._num_ok(26.0451, [26.0451]) is True


def test_narrate_enumeration_temizlenip_gecer(monkeypatch) -> None:
    # LLM verileri numaralı liste olarak yazsa bile sıra no'ları temizlenir → geçer.
    monkeypatch.setattr(
        narrate, "_request_narration",
        lambda prompt, cfg: "1. Durum: 20 segment tarandı\n2. Öne: en riskli skor 87",
    )
    out = narrate.narrate("report", {"segment": 20, "risk": 87}, _cfg(True), detail=True)
    assert out is not None
    assert "20 segment" in out and "1. Durum" not in out


def test_narrate_retry_ikinci_denemede_temiz(monkeypatch) -> None:
    # İlk çıktı uydurma sayı içerir (reddedilir), ikincisi temiz → temiz döner.
    seq = iter([
        "Risk %999 arttı.",                 # 999 girdide yok → red
        "20 segment tarandı; skor 87.",     # temiz → kabul
    ])
    monkeypatch.setattr(narrate, "_request_narration", lambda prompt, cfg: next(seq))
    out = narrate.narrate("report", {"segment": 20, "risk": 87}, _cfg(True))
    assert out is not None and "20 segment" in out
