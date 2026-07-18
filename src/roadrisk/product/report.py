"""Haftalık belediye brifingi üretimi (HTML, jinja2).

PDF yerine bağımsız (standalone) HTML tercih edildi: weasyprint'in sistem
bağımlılıkları (pango/cairo) demo kurulumunu ağırlaştırıyor; HTML çıktı her
tarayıcıda açılır ve yazdırılabilir. Tercih README'de belgelidir.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

from roadrisk.config import Config, get_config

logger = logging.getLogger(__name__)

_TEMPLATES = Path(__file__).parent / "templates"
REPORTS_DIR = Path(__file__).resolve().parents[3] / "reports"


def _fmt(value: float | None, digits: int) -> str:
    """Sayıyı rapor hücresi metnine çevirir (None → em-dash)."""
    if value is None:
        return "—"
    return str(round(float(value), digits))


def _backtest_rows() -> list[dict] | None:
    """reports/backtest.json'dan agregat model-vs-hotspot satırları (varsa)."""
    path = REPORTS_DIR / "backtest.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    agg = data.get("aggregate")
    if not agg:
        return None
    labels = {
        "hit_rate_mean": "İsabet oranı (Top-N'de ≥1 kaza)",
        "crash_capture_pct_pooled": "Kaza yakalama %",
        "ksi_capture_pct_pooled": "KSI yakalama %",
        "lift_vs_random_pooled": "Rastgeleye göre kaldıraç",
    }
    rows = []
    for key, label in labels.items():
        m = agg.get("model", {}).get(key)
        h = agg.get("hotspot", {}).get(key)
        if m is None and h is None:
            continue
        digits = 2 if key == "lift_vs_random" else 1
        rows.append(
            {"label": label, "model": _fmt(m, digits), "hotspot": _fmt(h, digits)}
        )
    return rows or None


def _narration(
    items: list[dict], emerging: list[dict], backtest: list[dict] | None,
    payload: dict, cfg: Config,
) -> str | None:
    """Rapordaki GERÇEK sayılardan doğal dil özeti (narration) üretir (varsa).

    Yalnız gerçek değerler facts'e girer; narrate katmanı yeni sayı üretemez ve
    LLM kapalıysa None döner (template özet kutusunu gizler).
    """
    from roadrisk.product import narrate as narrate_mod

    if not items:
        return None
    top = items[0]
    facts: dict = {
        "Öncelikli segment sayısı": len(items),
        "En riskli segment kimliği": top.get("segment_id"),
        "En riskli segment risk skoru (0-100)": top.get("risk_score"),
        "En riskli segment KSI yüzdelik (0-100)": top.get("ksi_score"),
        "Son 365 gün kaza sayısı (en riskli segment)": top.get("hist_crash_365d"),
        "Yeni (emerging) risk adayı sayısı": len(emerging),
        "Sıralama ölçütü": "KSI (şiddet-ağırlıklı)"
        if payload.get("ranking") == "ksi" else "P(kaza)",
    }
    if top.get("factors"):
        facts["En riskli segmentte baskın faktör"] = top["factors"][0].get("text")
    if backtest:
        by_label = {r["label"]: r for r in backtest}
        cap = by_label.get("Kaza yakalama %")
        if cap:
            facts["Model kaza yakalama (%)"] = cap["model"]
            facts["Hotspot kaza yakalama (%)"] = cap["hotspot"]
    return narrate_mod.narrate("report", facts, cfg, detail=True)


def render_report(
    payload: dict, week_start: str, cfg: Config, out_path: Path
) -> Path:
    """Öncelik yükünü (priority.top_priorities çıktısı) HTML'e işler."""
    env = Environment(
        loader=FileSystemLoader(_TEMPLATES),
        autoescape=select_autoescape(["html"]),
    )
    tpl = env.get_template("weekly_report.html.j2")
    items = payload["items"]
    emerging = [it for it in items if it.get("emerging")]
    backtest = _backtest_rows()
    narration = _narration(items, emerging, backtest, payload, cfg)
    html = tpl.render(
        region=cfg.region_name,
        generated_at=None,  # deterministik artifact: duvar-saati damgası yok
        title="Haftalık Güvenlik Brifingi",
        week_start=week_start,
        t_ref=payload["t"],
        ranking=payload["ranking"],
        items=items,
        emerging=emerging,
        backtest=backtest,
        narration=narration,
        narration_ai=narration is not None,  # _narration yalnız LLM'de dolu döner
        narration_source=cfg.narration.model,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    logger.info("Brifing yazıldı: %s", out_path)
    return out_path


def build_weekly_report(
    week_start: str | None = None, cfg: Config | None = None
) -> Path:
    """Uçtan uca haftalık brifing: servisleri yükler, Top-20'yi işler.

    `week_start` verilmezse veri penceresindeki son tam haftanın pazartesisi
    kullanılır (replay penceresi — dürüstçe geçmiş veri üzerinde).
    """
    from roadrisk.models.ksi import KsiService
    from roadrisk.models.predict import RiskService
    from roadrisk.product import priority

    cfg = cfg or get_config()
    if week_start is None:
        end = pd.Timestamp(cfg.date_end)
        week_start = (end - pd.Timedelta(days=end.dayofweek + 7)).strftime("%Y-%m-%d")

    # Referans an: hafta ortası akşam zirvesi (Çarşamba 18:00 yerel).
    t_ref = pd.Timestamp(f"{week_start}T18:00:00", tz="America/Los_Angeles").tz_convert(
        "UTC"
    ) + pd.Timedelta(days=2)

    risk_svc = RiskService.load(cfg)
    ksi_svc = KsiService.load(risk_svc, cfg)
    payload = priority.top_priorities(risk_svc, ksi_svc, t_ref, n=20)

    out = REPORTS_DIR / f"briefing_{week_start}.html"
    return render_report(payload, week_start, cfg, out)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    path = build_weekly_report()
    logger.info("Tamam: %s", path)
