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
from fastapi import FastAPI, HTTPException, Query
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


def _clamp_time(t: datetime) -> pd.Timestamp:
    """İstek zamanını veri aralığına kısıtlar ve saate yuvarlar (UTC)."""
    cfg = _state["cfg"]
    ts = pd.Timestamp(t)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    lo = pd.Timestamp(cfg.date_start, tz="UTC")
    hi = pd.Timestamp(cfg.date_end, tz="UTC") + pd.Timedelta(hours=23)
    return min(max(ts.floor("h"), lo), hi)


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
    # Saatlik hava (rozet için).
    wx = weather_mod.fetch_weather(cfg)
    wx_hourly = wx.groupby("time_utc", as_index=False).mean(numeric_only=True)
    # STGNN servisi (opsiyonel — checkpoint yoksa None).
    try:
        stgnn = STGNNService.load(cfg)
    except Exception:  # noqa: BLE001
        logger.exception("STGNN servisi yüklenemedi; yalnızca CatBoost.")
        stgnn = None
    # Suç indeksi (opsiyonel — parquet yoksa None; katman kapalı).
    crime = CrimeIndex.load(cfg) if cfg.crime is not None else None

    _state.update(
        cfg=cfg, svc=svc, graph=graph, segments=segments, centroids=centroids,
        weather=wx_hourly, stgnn=stgnn, crime=crime,
    )
    logger.info(
        "Servis hazır: %d segment. STGNN: %s, suç katmanı: %s",
        len(segments), stgnn is not None, crime is not None,
    )
    yield
    _state.clear()


app = FastAPI(title="RoadRisk AI", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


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
    if _state.get("stgnn") is not None:
        out.append(
            {"key": "stgnn", "label": "STGNN — günlük, merkez koridor", "scope": "district"}
        )
    return {"models": out}


@app.get("/segments")
def segments(
    t: datetime = Query(..., description="ISO zaman damgası"),
    bbox: str | None = Query(None, description="west,south,east,north"),
    model: str = Query("catboost", pattern="^(catboost|stgnn)$"),
    include: str | None = Query(None, description="virgüllü ek katmanlar: crime"),
) -> dict:
    """Verilen bbox, zaman ve model için risk skorlu segment GeoJSON'u döner.

    `include=crime` → her segment özelliğine `crime_risk` (tarihsel indeks,
    0-100) eklenir; bkz. /crime/meta yöntem beyanı.
    """
    ts = _clamp_time(t)
    if model == "stgnn":
        stgnn = _state.get("stgnn")
        if stgnn is None:
            raise HTTPException(404, "STGNN servisi mevcut değil.")
        scored = stgnn.score(ts)
    else:
        scored = _scored(ts)

    gdf = _state["segments"].merge(scored, on="segment_id", how="inner")
    if bbox:
        try:
            w, s, e, n = (float(v) for v in bbox.split(","))
        except ValueError as err:
            raise HTTPException(400, "bbox formatı: west,south,east,north") from err
        gdf = gdf.cx[w:e, s:n]

    cols = ["segment_id", "risk_score", "prob", "highway", "geometry"]
    out = gdf[cols].copy()
    out["risk_score"] = out["risk_score"].fillna(0).astype(int)
    out["prob"] = out["prob"].fillna(0.0).round(4)

    wants_crime = include is not None and "crime" in include.split(",")
    if wants_crime:
        crime = _state.get("crime")
        if crime is None:
            raise HTTPException(404, "Suç katmanı mevcut değil (make data).")
        cmap = crime.risk_by_segment(ts)
        out["crime_risk"] = out["segment_id"].map(cmap).fillna(0).astype(int)

    return {
        "t": ts.isoformat(),
        "model": model,
        "count": int(len(out)),
        "geojson": json.loads(out.to_json()),
    }


@app.get("/crime/meta")
def crime_meta() -> dict:
    """Suç katmanının yöntem beyanı (dürüstlük: tarihsel indeks, model değil)."""
    crime = _state.get("crime")
    if crime is None:
        raise HTTPException(404, "Suç katmanı mevcut değil.")
    return crime.meta()


def _weather_at(ts: pd.Timestamp) -> dict:
    wx = _state["weather"]
    row = wx[wx["time_utc"] == ts]
    if row.empty:
        return {}
    r = row.iloc[0]
    return {
        c: (None if pd.isna(r.get(c)) else float(r.get(c)))
        for c in ["precipitation", "temperature_2m", "wind_speed_10m", "weather_code"]
    }


@app.get("/weather", response_model=schemas.WeatherResponse)
def weather(t: datetime = Query(...)) -> schemas.WeatherResponse:
    ts = _clamp_time(t)
    return schemas.WeatherResponse(t=ts.to_pydatetime(), **_weather_at(ts))


@app.get("/risk/{segment_id}")
def risk(
    segment_id: str,
    t: datetime = Query(...),
    detail: bool = Query(False),
) -> dict:
    """Tek segment-zaman için risk skoru + SHAP açıklaması (+ opsiyonel detay)."""
    ts = _clamp_time(t)
    svc = _state["svc"]
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    top_k = 6 if detail else 3
    exp = explain_mod.explain(svc, segment_id, ts, top_k=top_k)
    resp = {
        "segment_id": segment_id,
        "t": ts.isoformat(),
        "risk_score": int(exp["risk_score"]),
        "prob": float(exp["prob"]),
        "factors": exp["factors"],
        "summary": exp["summary"],
    }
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
    ts = _clamp_time(t)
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


@app.post("/route", response_model=schemas.RouteResponse)
def route(req: schemas.RouteRequest) -> schemas.RouteResponse:
    """En hızlı + en güvenli (+ persona verilirse USD-maliyetli önerilen) rota.

    `persona` (standard | high_value | hazmat) verilirse yanıt ek olarak
    `recommended` rotası ve `summary.cost_comparison` ($ kıyası) içerir.
    """
    from roadrisk.routing import cost_model

    ts = _clamp_time(req.t)
    persona = None
    if req.persona is not None:
        try:
            persona = cost_model.resolve_persona(_state["cfg"], req.persona)
        except KeyError as err:
            raise HTTPException(422, str(err)) from err
    result = safe_route.compute_routes(
        _state["svc"], _state["graph"],
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts, lam=req.lam,
        crime=_state.get("crime"), persona=persona,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    # En riskli segmentler: persona varsa önerilen rotadan, yoksa güvenliden.
    ref_leg = result.get("recommended") or result["safest"]
    segs = ref_leg.get("segments", [])
    result["top_risky"] = sorted(
        segs, key=lambda s: s["risk_score"], reverse=True
    )[:5]
    return schemas.RouteResponse(**result)
