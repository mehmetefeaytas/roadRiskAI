"""Genel rapor motoru — panel çıktılarından zengin standalone HTML rapor üretir.

Her rapor türü (`kind`) için `reports/{kind}.html.j2` şablonu render edilir. Şablonlar
ortak `reports/base.html.j2` kabuğunu (CSS + Yazdır→PDF + narration + dürüstlük eki)
extend eder.

DÜRÜSTLÜK: Bu modül HİÇBİR SAYI ÜRETMEZ. Kendisine verilen `ctx` sözlüğü, çağıran
tarafça (API katmanı) sunucuda YENİDEN HESAPLANMIŞ gerçek model çıktısıdır; burada
yalnız tablo/açıklama olarak sunulur. Narration katmanına (`narrate.narrate(detail=True)`)
yalnız bu gerçek sayılar `facts` olarak verilir; narration `None` ise (LLM kapalı/
doğrulama başarısız) bölümlü deterministik metne düşülür — rapor yine tam çıkar.

Etiket sözleşmesi (bkz. README): GERÇEK / KURAL / SİMÜLE / VARSAYIM / GÖRELİ /
NARRATION. Şablonlar kind'e uygun etiketleri gösterir.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from roadrisk.config import Config, get_config
from roadrisk.product import narrate as narrate_mod

logger = logging.getLogger(__name__)

_TEMPLATES = Path(__file__).parent / "templates"

# kind → insan-okunur rapor başlığı (şablon `title` bloğunda kullanılır).
REPORT_TITLES = {
    "route": "Rota Güvenlik-Maliyet Raporu",
    "batch": "Toplu Teslimat Plan Raporu",
    "pricing": "Sigorta Risk-Maruziyet Raporu",
    "claim": "Hasar Bağlamı Raporu",
    "simulate": "Müdahale Simülasyonu Raporu",
    "segment": "Segment Risk Profili Raporu",
    "backtest": "Backtest Doğrulama Raporu",
    "executive": "Yönetici Güvenlik Brifingi",
    "compare": "Segment Karşılaştırma Raporu",
}


def _env() -> Environment:
    """Jinja2 ortamı (report.py deseni; HTML autoescape)."""
    return Environment(
        loader=FileSystemLoader(str(_TEMPLATES)),
        autoescape=select_autoescape(["html", "xml"]),
    )


def _g(d: Any, *keys: str, default: Any = None) -> Any:
    """İç içe sözlükten güvenli değer çekme (ctx dict veya model_dump)."""
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur or cur[k] is None:
            return default
        cur = cur[k]
    return cur


# --- kind başına narration facts (yalnız gerçek sayılar) ------------------------

def _facts_route(ctx: dict) -> dict[str, Any]:
    s = ctx.get("summary", {})
    facts: dict[str, Any] = {
        "En hızlı rota süresi (dk)": _g(s, "fastest_min"),
        "En güvenli rota süresi (dk)": _g(s, "safest_min"),
        "Ek süre (dk)": _g(s, "extra_min"),
        "Risk azalması (%)": _g(s, "risk_reduction_pct"),
    }
    cc = _g(s, "cost_comparison")
    if cc:
        facts["Önerilen rota ek maliyeti ($)"] = cc.get("extra_cost_usd")
        facts["Kaza riski azalması (%)"] = cc.get("crash_reduction_pct")
        facts["Suç maruziyeti azalması (%)"] = cc.get("crime_reduction_pct")
    return {k: v for k, v in facts.items() if v is not None}


def _facts_batch(ctx: dict) -> dict[str, Any]:
    t = ctx.get("total", {})
    return {
        "Durak sayısı": max(len(ctx.get("ordered_stops", [])) - 1, 0),
        "Toplam mesafe (km)": round(float(_g(t, "distance_m", default=0)) / 1000.0, 1),
        "Toplam süre (dk)": _g(t, "time_min"),
        "Operasyon maliyeti ($)": _g(t, "ops_usd"),
        "Güvenlik maliyeti ($)": _g(t, "safety_usd"),
        "Toplam maliyet ($)": _g(t, "total_usd"),
    }


def _facts_pricing(ctx: dict) -> dict[str, Any]:
    pr = ctx.get("pricing", {})
    return {
        "Yıllık prim ($)": _g(pr, "premium_usd"),
        "Profil": _g(pr, "profile"),
        "Taban prim ($)": _g(pr, "base_rate_usd"),
        "Risk yükü ($)": _g(pr, "risk_load_usd"),
        "Segment sayısı": len(ctx.get("segments", [])),
        "Ortalama risk": ctx.get("mean_risk"),
        "Yıllık maruziyet (km)": ctx.get("total_exposure_km"),
    }


def _facts_claim(ctx: dict) -> dict[str, Any]:
    facts = {
        "Risk skoru": ctx.get("risk_score"),
        "Ağ persentili": ctx.get("network_percentile"),
    }
    iv = ctx.get("interval")
    if iv:
        facts["Belirsizlik bandı alt"] = iv[0]
        facts["Belirsizlik bandı üst"] = iv[1]
    return {k: v for k, v in facts.items() if v is not None}


def _facts_simulate(ctx: dict) -> dict[str, Any]:
    s = ctx.get("summary", {})
    facts = {
        "Etkilenen segment sayısı": _g(s, "n_segments"),
        "Ortalama risk (önce)": _g(s, "mean_risk_before"),
        "Ortalama risk (sonra)": _g(s, "mean_risk_after"),
        "Ortalama risk değişimi": _g(s, "mean_risk_delta"),
        "Risk maruziyeti değişimi": _g(s, "risk_exposure_delta"),
    }
    if _g(s, "mean_ksi_delta") is not None:
        facts["Ortalama KSI değişimi"] = _g(s, "mean_ksi_delta")
    return {k: v for k, v in facts.items() if v is not None}


def _facts_segment(ctx: dict) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "Segment": ctx.get("segment_id"),
        "Risk skoru": ctx.get("risk_score"),
    }
    iv = ctx.get("interval")
    if iv:
        facts["Belirsizlik bandı alt"] = iv[0]
        facts["Belirsizlik bandı üst"] = iv[1]
    if ctx.get("crime_risk") is not None:
        facts["Suç risk indeksi"] = ctx["crime_risk"]
    factors = ctx.get("factors") or []
    if factors:
        facts["Baskın faktör"] = factors[0].get("text", "")
    monthly = _g(ctx, "monthly", "points") or []
    if monthly:
        facts["Aylık trend ilk ay riski"] = monthly[0].get("risk_score")
        facts["Aylık trend son ay riski"] = monthly[-1].get("risk_score")
    return {k: v for k, v in facts.items() if v is not None}


def _round(v: Any, d: int = 2) -> Any:
    """Sayıyı okunabilirlik için yuvarlar (None'ı korur)."""
    return round(float(v), d) if isinstance(v, (int | float)) else v


def _facts_backtest(ctx: dict) -> dict[str, Any]:
    agg = ctx.get("aggregate", {})
    model, hot = agg.get("model", {}), agg.get("hotspot", {})
    return {
        "Değerlendirilen ay sayısı": agg.get("months_evaluated"),
        "Model kaza yakalama (%)": _round(model.get("crash_capture_pct_pooled")),
        "Hotspot kaza yakalama (%)": _round(hot.get("crash_capture_pct_pooled")),
        "Model KSI yakalama (%)": _round(model.get("ksi_capture_pct_pooled")),
        "Hotspot KSI yakalama (%)": _round(hot.get("ksi_capture_pct_pooled")),
    }


def _facts_executive(ctx: dict) -> dict[str, Any]:
    items = ctx.get("items", [])
    facts: dict[str, Any] = {
        "Öncelikli segment sayısı": len(items),
        "Emerging risk adayı sayısı": len(ctx.get("emerging", [])),
        "Hava durumu uyarısı sayısı": len(ctx.get("weather_alerts", [])),
    }
    if items:
        top = items[0]
        facts["En riskli segment"] = top.get("segment_id")
        if top.get("ksi_score") is not None:
            facts["En riskli segment KSI"] = top.get("ksi_score")
        facts["En riskli segment risk skoru"] = top.get("risk_score")
    bt = ctx.get("backtest")
    if bt:
        agg = bt.get("aggregate", {})
        facts["Model kaza yakalama (%)"] = _round(_g(agg, "model", "crash_capture_pct_pooled"))
        facts["Hotspot kaza yakalama (%)"] = _round(_g(agg, "hotspot", "crash_capture_pct_pooled"))
    return {k: v for k, v in facts.items() if v is not None}


def _facts_compare(ctx: dict) -> dict[str, Any]:
    facts: dict[str, Any] = {"Karşılaştırılan segment sayısı": len(ctx.get("segments", []))}
    for seg in ctx.get("segments", []):
        facts[f"{seg.get('segment_id')} risk skoru"] = seg.get("risk_score")
    return {k: v for k, v in facts.items() if v is not None}


_FACTS_BUILDERS = {
    "route": _facts_route,
    "batch": _facts_batch,
    "pricing": _facts_pricing,
    "claim": _facts_claim,
    "simulate": _facts_simulate,
    "segment": _facts_segment,
    "backtest": _facts_backtest,
    "executive": _facts_executive,
    "compare": _facts_compare,
}


def facts_for(kind: str, ctx: dict) -> dict[str, Any]:
    """kind'e uygun narration facts sözlüğü (yalnız gerçek sayılar)."""
    builder = _FACTS_BUILDERS.get(kind)
    return builder(ctx) if builder else {}


def render(
    kind: str,
    ctx: dict,
    cfg: Config | None = None,
    *,
    generated_at: str,
    out_path: Path | None = None,
) -> str:
    """`kind` raporunu gerçek `ctx`'ten HTML string olarak render eder.

    Narration önce LLM ile denenir (`detail=True`, bölümlü); başarısızsa bölümlü
    deterministik metne düşülür. `out_path` verilirse dosyaya da yazılır (arşiv).
    """
    cfg = cfg or get_config()
    if kind not in REPORT_TITLES:
        raise ValueError(f"Bilinmeyen rapor türü: {kind}")

    facts = facts_for(kind, ctx)
    narration = narrate_mod.narrate(kind, facts, cfg, detail=True) if facts else None
    if narration:
        narration_ai, narration_source = True, cfg.narration.model
    else:
        narration = (
            narrate_mod.deterministic_summary(facts, detail=True) if facts else None
        )
        narration_ai, narration_source = False, "deterministic"

    tmpl = _env().get_template(f"reports/{kind}.html.j2")
    html = tmpl.render(
        ctx=ctx,
        title=REPORT_TITLES[kind],
        region=cfg.region_name,
        generated_at=generated_at,
        narration=narration,
        narration_ai=narration_ai,
        narration_source=narration_source,
    )
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(html, encoding="utf-8")
        logger.info("Rapor yazıldı: %s (%s)", out_path, kind)
    return html
