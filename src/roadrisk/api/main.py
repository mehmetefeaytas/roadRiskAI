"""Faz 6 + Geliştirme Turu 2: FastAPI serving katmanı.

Başlangıçta CatBoost servisi (saatlik, tüm ağ) + STGNN servisi (günlük, merkez
koridor — varsa) + graf + hava + segment merkezleri yüklenir. Skorlama saat
bazında önbelleğe alınır.

Endpoint'ler:
- GET  /health
- GET  /segments?bbox=&t=&model=catboost|stgnn   → risk skorlu segment GeoJSON
- GET  /risk/{segment_id}?t=&detail=false          → skor + SHAP (+ detay)
- GET  /risk/{segment_id}/timeline?date=           → 24 saatlik risk (sparkline)
- GET  /hotspots?t=&bbox=&n=                        → en riskli N segment
- GET  /weather?t=                                  → o anki hava
- POST /route                                       → en hızlı + en güvenli + segment dökümü
"""

from __future__ import annotations

import json
import logging
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from roadrisk.api import schemas
from roadrisk.config import get_config
from roadrisk.data import weather as weather_mod
from roadrisk.features.crime_index import CrimeIndex
from roadrisk.models import explain as explain_mod
from roadrisk.models.predict import RiskService
from roadrisk.models.stgnn_service import STGNNService
from roadrisk.routing import safe_route

logger = logging.getLogger(__name__)

_state: dict = {}
_SCORE_CACHE: OrderedDict[str, pd.DataFrame] = OrderedDict()
_CACHE_MAX = 64


def _resolve_time(t: datetime) -> tuple[pd.Timestamp, str]:
    """İstek zamanını (zaman, mod) çiftine çözer.

    Modlar (dürüstlük — UI rozetleri bu alandan beslenir):
      * ``replay``   — geçmiş veri penceresi (simüle gerçek zamanlı replay).
        Pencere dışına düşen geçmiş zamanlar pencere sınırına kelepçelenir.
      * ``forecast`` — şimdi..+48s: gerçek Open-Meteo TAHMİN havasıyla skorlama.
        +48s ötesi son tahmin saatine kelepçelenir.
    """
    cfg = _state["cfg"]
    ts = pd.Timestamp(t)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    ts = ts.floor("h")
    lo = pd.Timestamp(cfg.date_start, tz="UTC")
    hi = pd.Timestamp(cfg.date_end, tz="UTC") + pd.Timedelta(hours=23)
    now = pd.Timestamp.now(tz="UTC").floor("h")
    fc_hi = now + pd.Timedelta(hours=48)

    if ts <= hi:
        return max(ts, lo), "replay"
    if ts < now:  # veri penceresi ile bugün arası: kayıt yok → pencere sonu
        return hi, "replay"
    return min(ts, fc_hi), "forecast"


def _clamp_time(t: datetime) -> pd.Timestamp:
    """Geriye dönük yardımcı: yalnız çözülen zamanı döner."""
    return _resolve_time(t)[0]


def _cache_headers(response: Response, mode: str) -> None:
    """Replay yanıtları değişmez (geçmiş veri) → tarayıcı önbelleğine izin ver.

    Kaydırıcıda ileri-geri gezinme aynı URL'leri üretir; `max-age` sayesinde
    tekrar istek hiç ağa çıkmaz. Forecast içerikleri tazedir → no-store.
    """
    if mode == "replay":
        response.headers["Cache-Control"] = "public, max-age=86400"
    else:
        response.headers["Cache-Control"] = "no-store"


def _scored(ts: pd.Timestamp) -> pd.DataFrame:
    """t anındaki tüm segment risklerini (CatBoost, önbellekli) döner."""
    key = ts.isoformat()
    if key in _SCORE_CACHE:
        _SCORE_CACHE.move_to_end(key)
        return _SCORE_CACHE[key]
    scored = _state["svc"].score_all(ts)
    _SCORE_CACHE[key] = scored
    if len(_SCORE_CACHE) > _CACHE_MAX:
        _SCORE_CACHE.popitem(last=False)
    return scored


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO)
    cfg = get_config()
    logger.info("Model ve tablolar yükleniyor...")
    svc = RiskService.load(cfg)
    graph = safe_route.roads.load_graph(cfg)
    segments = svc.segments.copy()
    segments["geometry"] = segments.geometry.simplify(0.00005)
    # Segment merkezleri (hotspot/harita odak için).
    cen = svc.segments.geometry.to_crs(3857).centroid.to_crs(4326)
    centroids = dict(
        zip(svc.segments["segment_id"], zip(cen.y.to_numpy(), cen.x.to_numpy(), strict=True),
            strict=True)
    )
    # /segments için önceden hesaplanmış hafif geometri önbelleği:
    # koordinatlar 5 ondalığa (~1 m) yuvarlanır — payload ~%40 küçülür; bbox
    # filtresi merkez-nokta numpy maskesiyle yapılır (geopandas .cx'ten hızlı).
    import numpy as np

    geom_cache = {
        "ids": segments["segment_id"].to_numpy(),
        "lat": np.array([centroids[s][0] for s in segments["segment_id"]]),
        "lon": np.array([centroids[s][1] for s in segments["segment_id"]]),
        "highway": segments["highway"].astype(str).to_numpy(),
        "coords": [
            [[round(x, 5), round(y, 5)] for x, y in geom.coords]
            for geom in segments.geometry
        ],
    }
    # Saatlik hava (rozet için).
    wx = weather_mod.fetch_weather(cfg)
    wx_hourly = wx.groupby("time_utc", as_index=False).mean(numeric_only=True)
    # STGNN servisi (opsiyonel — checkpoint yoksa None).
    try:
        stgnn = STGNNService.load(cfg)
    except Exception:  # noqa: BLE001
        logger.exception("STGNN servisi yüklenemedi; yalnızca CatBoost.")
        stgnn = None
    # Suç katmanı: varsayılan tarihsel İNDEKS; `crime.serve_model: true` ise
    # CatBoost tahmin modeli servis edilir (yüklenemezse indekse düşülür).
    crime = None
    if cfg.crime is not None:
        if cfg.crime.serve_model:
            from roadrisk.models.crime_model import CrimeModelService

            try:
                crime = CrimeModelService.load(cfg, svc.segments)
            except Exception:  # noqa: BLE001
                logger.exception("Suç modeli servisi yüklenemedi; indekse düşülüyor.")
        if crime is None:
            crime = CrimeIndex.load(cfg)
    # KSI (şiddet-ağırlıklı) öncelik modeli (opsiyonel).
    from roadrisk.models.ksi import KsiService

    ksi = KsiService.load(svc, cfg)

    _state.update(
        cfg=cfg, svc=svc, graph=graph, segments=segments, centroids=centroids,
        weather=wx_hourly, stgnn=stgnn, crime=crime, ksi=ksi, geom=geom_cache,
    )
    logger.info(
        "Servis hazır: %d segment. STGNN: %s, suç katmanı: %s",
        len(segments), stgnn is not None, crime is not None,
    )
    yield
    _state.clear()


# orjson: 27k feature'lık GeoJSON serileştirmesi standart json'dan ~5× hızlı.
from fastapi.responses import ORJSONResponse  # noqa: E402

app = FastAPI(
    title="RoadRisk AI", version="0.3.0", lifespan=lifespan,
    default_response_class=ORJSONResponse,
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
# 7.8 MB'lık tüm-şehir GeoJSON yanıtı gzip ile ~0.86 MB'a iner (9×).
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402

app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.get("/health", response_model=schemas.HealthResponse)
def health() -> schemas.HealthResponse:
    cfg = _state["cfg"]
    return schemas.HealthResponse(
        region=cfg.region_name,
        n_segments=len(_state["segments"]),
        date_start=str(cfg.date_start),
        date_end=str(cfg.date_end),
        crime_layer=_state.get("crime") is not None,
    )


@app.get("/models")
def models() -> dict:
    """Kullanılabilir modeller ve kapsamları (arayüz model seçici için)."""
    out = [{"key": "catboost", "label": "CatBoost — saatlik, tüm ağ", "scope": "all"}]
    stgnn = _state.get("stgnn")
    if stgnn is not None:
        full = getattr(stgnn, "scope", "district") == "full"
        out.append(
            {
                "key": "stgnn",
                "label": "STGNN — günlük, tüm ağ" if full else "STGNN — günlük, merkez koridor",
                "scope": "all" if full else "district",
            }
        )
    return {"models": out}


@app.get("/segments")
def segments(
    response: Response,
    t: datetime = Query(..., description="ISO zaman damgası"),
    bbox: str | None = Query(None, description="west,south,east,north"),
    model: str = Query("catboost", pattern="^(catboost|stgnn)$"),
    include: str | None = Query(None, description="virgüllü ek katmanlar: crime"),
) -> dict:
    """Verilen bbox, zaman ve model için risk skorlu segment GeoJSON'u döner.

    `include=crime` → her segment özelliğine `crime_risk` (tarihsel indeks,
    0-100) eklenir; bkz. /crime/meta yöntem beyanı. Yanıttaki `mode` alanı
    `replay` (geçmiş) | `forecast` (48s tahmin havası) ayrımını taşır.
    """
    import numpy as np

    ts, mode = _resolve_time(t)
    _cache_headers(response, mode)
    if model == "stgnn":
        stgnn = _state.get("stgnn")
        if stgnn is None:
            raise HTTPException(404, "STGNN servisi mevcut değil.")
        scored = stgnn.score(ts)
    else:
        scored = _scored(ts)

    g = _state["geom"]
    mask = np.ones(len(g["ids"]), dtype=bool)
    if bbox:
        try:
            w, s, e, n = (float(v) for v in bbox.split(","))
        except ValueError as err:
            raise HTTPException(400, "bbox formatı: west,south,east,north") from err
        mask = (g["lon"] >= w) & (g["lon"] <= e) & (g["lat"] >= s) & (g["lat"] <= n)

    wants = set(include.split(",")) if include else set()
    has_interval = "interval" in wants and "risk_lo" in scored.columns
    # Skor sözlükleri (saatlik önbellekten; STGNN yalnız ilçe kapsamını döner).
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    prob_map = dict(zip(scored["segment_id"], scored["prob"], strict=True))
    if has_interval:
        lo_map = dict(zip(scored["segment_id"], scored["risk_lo"], strict=True))
        hi_map = dict(zip(scored["segment_id"], scored["risk_hi"], strict=True))
    cmap: dict | None = None
    if "crime" in wants:
        crime = _state.get("crime")
        if crime is None:
            raise HTTPException(404, "Suç katmanı mevcut değil (make data).")
        cmap = crime.risk_by_segment(ts)

    features = []
    idx = np.nonzero(mask)[0]
    for i in idx:
        sid = g["ids"][i]
        risk = risk_map.get(sid)
        if risk is None:  # model kapsamı dışında (örn. STGNN ilçe dışı)
            continue
        props = {
            "segment_id": sid,
            "risk_score": int(risk),
            "prob": round(float(prob_map[sid]), 4),
            "highway": g["highway"][i],
        }
        if has_interval:
            props["risk_lo"] = int(lo_map[sid])
            props["risk_hi"] = int(hi_map[sid])
        if cmap is not None:
            props["crime_risk"] = int(cmap.get(sid, 0))
        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "LineString", "coordinates": g["coords"][i]},
            }
        )

    return {
        "t": ts.isoformat(),
        "mode": mode,
        "model": model,
        "count": len(features),
        "geojson": {"type": "FeatureCollection", "features": features},
    }


@app.get("/crime/meta")
def crime_meta() -> dict:
    """Suç katmanının yöntem beyanı (dürüstlük: tarihsel indeks, model değil)."""
    crime = _state.get("crime")
    if crime is None:
        raise HTTPException(404, "Suç katmanı mevcut değil.")
    return crime.meta()


def _weather_at(ts: pd.Timestamp, mode: str = "replay") -> dict:
    wx = _state["weather"]
    row = wx[wx["time_utc"] == ts]
    if row.empty and mode == "forecast":
        try:
            fc = weather_mod.fetch_forecast(_state["cfg"])
            row = fc[fc["time_utc"] == ts]
        except Exception:  # noqa: BLE001 - ağ hatasında boş dön (uydurma yok)
            logger.exception("Forecast havası alınamadı.")
    if row.empty:
        return {}
    r = row.iloc[0]
    return {
        c: (None if pd.isna(r.get(c)) else float(r.get(c)))
        for c in ["precipitation", "temperature_2m", "wind_speed_10m", "weather_code"]
    }


@app.get("/weather", response_model=schemas.WeatherResponse)
def weather(response: Response, t: datetime = Query(...)) -> schemas.WeatherResponse:
    ts, mode = _resolve_time(t)
    _cache_headers(response, mode)
    return schemas.WeatherResponse(
        t=ts.to_pydatetime(), mode=mode, **_weather_at(ts, mode)
    )


@app.get("/risk/{segment_id}")
def risk(
    response: Response,
    segment_id: str,
    t: datetime = Query(...),
    detail: bool = Query(False),
) -> dict:
    """Tek segment-zaman için risk skoru + SHAP açıklaması (+ opsiyonel detay)."""
    ts, mode = _resolve_time(t)
    _cache_headers(response, mode)
    svc = _state["svc"]
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    top_k = 6 if detail else 3
    exp = explain_mod.explain(svc, segment_id, ts, top_k=top_k)
    resp = {
        "segment_id": segment_id,
        "t": ts.isoformat(),
        "mode": mode,
        "risk_score": int(exp["risk_score"]),
        "prob": float(exp["prob"]),
        "factors": exp["factors"],
        "summary": exp["summary"],
    }
    if svc.bands is not None:
        lo, hi = svc.bands.interval(pd.Series([exp["risk_score"]]).to_numpy())
        resp["interval"] = [int(lo[0]), int(hi[0])]
    crime = _state.get("crime")
    if crime is not None:
        resp["crime_risk"] = crime.risk(segment_id, ts)
    # Kural tabanlı önlem önerileri (source=rule_based etiketli — model çıktısı değil).
    from roadrisk.product import interventions as interventions_mod

    resp["interventions"] = interventions_mod.suggest(exp["factors"])
    if detail:
        frame = svc._feature_frame([segment_id], ts).iloc[0]
        resp["detail"] = {
            "road": {
                "highway": frame.get("highway"),
                "length_m": _num(frame.get("length_m")),
                "lanes": _num(frame.get("lanes")),
                "maxspeed_kph": _num(frame.get("maxspeed_kph")),
                "junction_degree": _num(frame.get("junction_degree")),
                "sinuosity": _num(frame.get("sinuosity")),
            },
            "weather": _weather_at(ts),
            "history": {
                "hist_crash_count": _num(frame.get("hist_crash_count")),
                "hist_crash_30d": _num(frame.get("hist_crash_30d")),
                "neigh_crash_30d": _num(frame.get("neigh_crash_30d")),
            },
            "time": {
                "hour": _num(frame.get("hour")),
                "is_dark": _num(frame.get("is_dark")),
                "is_weekend": _num(frame.get("is_weekend")),
                "is_holiday": _num(frame.get("is_holiday")),
            },
        }
    return resp


def _num(v) -> float | int | str | None:  # noqa: ANN001
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str):
        return v
    return round(float(v), 3)


@app.get("/risk/{segment_id}/timeline")
def timeline(segment_id: str, date: str = Query(..., description="YYYY-MM-DD")) -> dict:
    """Bir günün 24 saati için segment riski (sparkline)."""
    svc = _state["svc"]
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    base = pd.Timestamp(date + "T00:00:00", tz="UTC")
    stamps = [_clamp_time((base + pd.Timedelta(hours=h)).to_pydatetime()) for h in range(24)]
    risks = svc.score_timeline(segment_id, stamps)
    points = [{"hour": h, "risk_score": risks[h]} for h in range(24)]
    return {"segment_id": segment_id, "date": date, "points": points}


@app.get("/hotspots")
def hotspots(
    t: datetime = Query(...),
    n: int = Query(20, ge=1, le=100),
    bbox: str | None = Query(None),
) -> dict:
    """t anındaki en riskli N segment (CatBoost)."""
    ts, _mode = _resolve_time(t)
    scored = _scored(ts)
    df = scored
    if bbox:
        w, s, e, n_ = (float(v) for v in bbox.split(","))
        cen = _state["centroids"]
        mask = df["segment_id"].map(
            lambda sid: (lambda p: p and s <= p[0] <= n_ and w <= p[1] <= e)(cen.get(sid))
        )
        df = df[mask]
    top = df.nlargest(n, "risk_score")
    cen = _state["centroids"]
    items = [
        {"segment_id": r.segment_id, "risk_score": int(r.risk_score),
         "lat": cen[r.segment_id][0], "lng": cen[r.segment_id][1]}
        for r in top.itertuples()
        if r.segment_id in cen
    ]
    return {"t": ts.isoformat(), "hotspots": items}


_PRIORITY_CACHE: OrderedDict[str, dict] = OrderedDict()


@app.get("/priority")
def priority_endpoint(
    t: datetime = Query(...),
    n: int = Query(20, ge=1, le=100),
) -> dict:
    """Belediye Top-N öncelik listesi (KSI-ağırlıklı + emerging + önlemler).

    Önlemler kural tabanlıdır ve `source: "rule_based"` etiketi taşır
    (model çıktısı DEĞİL — UI aynı etiketi gösterir).
    """
    from roadrisk.product import priority as priority_mod

    ts, mode = _resolve_time(t)
    key = f"{ts.isoformat()}|{n}"
    if key in _PRIORITY_CACHE:
        _PRIORITY_CACHE.move_to_end(key)
        return _PRIORITY_CACHE[key]
    payload = priority_mod.top_priorities(
        _state["svc"], _state.get("ksi"), ts, n=n, centroids=_state["centroids"]
    )
    payload["mode"] = mode
    _PRIORITY_CACHE[key] = payload
    if len(_PRIORITY_CACHE) > 16:
        _PRIORITY_CACHE.popitem(last=False)
    return payload


@app.get("/report/weekly")
def weekly_report():  # noqa: ANN201 - FileResponse (lazy import)
    """En son üretilmiş haftalık brifing HTML'ini döner (make report)."""
    from fastapi.responses import FileResponse

    from roadrisk.product.report import REPORTS_DIR

    files = sorted(REPORTS_DIR.glob("briefing_*.html"))
    if not files:
        raise HTTPException(404, "Brifing yok — önce `make report`.")
    return FileResponse(files[-1], media_type="text/html")


@app.get("/backtest/summary")
def backtest_summary() -> dict:
    """Backtest sonuçları (model vs klasik hotspot). Yoksa 404 + yönerge."""
    from roadrisk.product.report import REPORTS_DIR

    path = REPORTS_DIR / "backtest.json"
    if not path.exists():
        raise HTTPException(404, "Backtest raporu yok — önce `make backtest`.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/route", response_model=schemas.RouteResponse)
def route(req: schemas.RouteRequest) -> schemas.RouteResponse:
    """En hızlı + en güvenli (+ persona verilirse USD-maliyetli önerilen) rota.

    `persona` (standard | high_value | hazmat) verilirse yanıt ek olarak
    `recommended` rotası ve `summary.cost_comparison` ($ kıyası) içerir.
    """
    from roadrisk.routing import cost_model

    ts, mode = _resolve_time(req.t)
    persona = None
    if req.persona is not None:
        try:
            persona = cost_model.resolve_persona(_state["cfg"], req.persona)
        except KeyError as err:
            raise HTTPException(422, str(err)) from err
    scored = _scored(ts)  # saat önbelleği rota için de kullanılır
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    result = safe_route.compute_routes(
        _state["svc"], _state["graph"],
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts, lam=req.lam,
        crime=_state.get("crime"), persona=persona, risk_map=risk_map,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    # En riskli segmentler: persona varsa önerilen rotadan, yoksa güvenliden.
    ref_leg = result.get("recommended") or result["safest"]
    segs = ref_leg.get("segments", [])
    result["top_risky"] = sorted(
        segs, key=lambda s: s["risk_score"], reverse=True
    )[:5]
    result["mode"] = mode
    return schemas.RouteResponse(**result)


@app.post("/route/alternatives", response_model=schemas.AlternativesResponse)
def route_alternatives(req: schemas.RouteRequest) -> schemas.AlternativesResponse:
    """Pareto rota alternatifleri: operasyon($) vs güvenlik($) cephesi.

    `persona` ZORUNLUDUR. Ağırlıklı-toplam taraması (α ∈ 0.25..4) — cephenin
    dışbükey kısmı; yanıt `method` alanıyla bunu beyan eder.
    """
    from roadrisk.routing import cost_model

    if req.persona is None:
        raise HTTPException(422, "Alternatifler için persona zorunludur.")
    try:
        persona = cost_model.resolve_persona(_state["cfg"], req.persona)
    except KeyError as err:
        raise HTTPException(422, str(err)) from err
    ts, mode = _resolve_time(req.t)
    scored = _scored(ts)
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    result = safe_route.pareto_routes(
        _state["svc"], _state["graph"],
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts, persona=persona,
        crime=_state.get("crime"), risk_map=risk_map,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    result["mode"] = mode
    return schemas.AlternativesResponse(**result)


@app.post("/route/departure_scan", response_model=schemas.DepartureScanResponse)
def departure_scan(req: schemas.DepartureScanRequest) -> schemas.DepartureScanResponse:
    """Kalkış saati taraması: pencere içindeki her adımda rota metrikleri.

    En iyi kalkış: persona verilmişse önerilen rotanın toplam USD maliyeti,
    verilmemişse en güvenli rotanın risk maruziyeti minimize edilir.
    """
    from roadrisk.routing import cost_model

    persona = None
    if req.persona is not None:
        try:
            persona = cost_model.resolve_persona(_state["cfg"], req.persona)
        except KeyError as err:
            raise HTTPException(422, str(err)) from err

    points: list[schemas.DeparturePoint] = []
    for h in range(0, req.window_h + 1, req.step_h):
        t_raw = pd.Timestamp(req.start_t) + pd.Timedelta(hours=h)
        ts, mode = _resolve_time(t_raw.to_pydatetime())
        scored = _scored(ts)
        risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
        result = safe_route.compute_routes(
            _state["svc"], _state["graph"],
            origin=(req.origin.lat, req.origin.lng),
            dest=(req.dest.lat, req.dest.lng),
            t=ts, lam=req.lam,
            crime=_state.get("crime"), persona=persona, risk_map=risk_map,
        )
        if result is None:
            raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
        leg = result.get("recommended") or result["safest"]
        cc = result["summary"].get("cost_comparison")
        points.append(
            schemas.DeparturePoint(
                t=ts.to_pydatetime(),
                mode=mode,
                time_min=round(float(leg["time_min"]), 1),
                mean_risk=round(float(leg["mean_risk"]), 1),
                mean_crime_risk=round(float(leg["mean_crime_risk"]), 1),
                risk_exposure=round(float(leg["risk_exposure"]), 0),
                total_cost_usd=(cc or {}).get("recommended_total_usd"),
            )
        )

    def _objective(p: schemas.DeparturePoint) -> float:
        return p.total_cost_usd if p.total_cost_usd is not None else p.risk_exposure

    best = min(points, key=_objective)
    return schemas.DepartureScanResponse(
        points=points, best_departure=best,
        objective="total_cost_usd" if persona is not None else "risk_exposure",
    )
