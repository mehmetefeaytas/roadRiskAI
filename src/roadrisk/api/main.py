"""Faz 6: FastAPI serving katmanı.

Başlangıçta model + tablolar + graf bir kez yüklenir. Skorlama saat bazında
önbelleğe alınır (zaman kaydırıcısı tekrar ziyaret ettiğinde hızlı olsun).

Endpoint'ler:
- GET  /health
- GET  /segments?bbox=west,south,east,north&t=<iso>  → risk skorlu segment GeoJSON
- GET  /risk/{segment_id}?t=<iso>                      → skor + SHAP faktörleri
- POST /route                                          → en hızlı + en güvenli rota
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from roadrisk.api import schemas
from roadrisk.config import get_config
from roadrisk.models import explain as explain_mod
from roadrisk.models.predict import RiskService
from roadrisk.routing import safe_route

logger = logging.getLogger(__name__)

# Uygulama durumu (lifespan'de doldurulur).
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
    """t anındaki tüm segment risklerini (önbellekli) döner."""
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
    # Hafif geometri sadeleştirme (payload küçültme).
    segments["geometry"] = segments.geometry.simplify(0.00005)
    _state.update(cfg=cfg, svc=svc, graph=graph, segments=segments)
    logger.info("Servis hazır: %d segment.", len(segments))
    yield
    _state.clear()


app = FastAPI(title="RoadRisk AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=schemas.HealthResponse)
def health() -> schemas.HealthResponse:
    cfg = _state["cfg"]
    return schemas.HealthResponse(
        region=cfg.region_name,
        n_segments=len(_state["segments"]),
        date_start=str(cfg.date_start),
        date_end=str(cfg.date_end),
    )


@app.get("/segments")
def segments(
    t: datetime = Query(..., description="ISO zaman damgası"),
    bbox: str | None = Query(None, description="west,south,east,north"),
) -> dict:
    """Verilen bbox ve zaman için risk skorlu segment GeoJSON'u döner."""
    ts = _clamp_time(t)
    scored = _scored(ts)
    gdf = _state["segments"].merge(scored, on="segment_id", how="left")

    if bbox:
        try:
            w, s, e, n = (float(v) for v in bbox.split(","))
        except ValueError as err:
            raise HTTPException(400, "bbox formatı: west,south,east,north") from err
        gdf = gdf.cx[w:e, s:n]

    out = gdf[["segment_id", "risk_score", "prob", "highway", "geometry"]].copy()
    out["risk_score"] = out["risk_score"].fillna(0).astype(int)
    out["prob"] = out["prob"].fillna(0.0).round(4)
    import json

    return {
        "t": ts.isoformat(),
        "count": int(len(out)),
        "geojson": json.loads(out.to_json()),
    }


@app.get("/risk/{segment_id}", response_model=schemas.RiskResponse)
def risk(segment_id: str, t: datetime = Query(...)) -> schemas.RiskResponse:
    """Tek segment-zaman için risk skoru + SHAP açıklaması."""
    ts = _clamp_time(t)
    svc = _state["svc"]
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    exp = explain_mod.explain(svc, segment_id, ts, top_k=3)
    return schemas.RiskResponse(
        segment_id=segment_id,
        t=ts.to_pydatetime(),
        risk_score=int(exp["risk_score"]),
        prob=float(exp["prob"]),
        factors=[schemas.RiskFactor(**f) for f in exp["factors"]],
        summary=exp["summary"],
    )


@app.post("/route", response_model=schemas.RouteResponse)
def route(req: schemas.RouteRequest) -> schemas.RouteResponse:
    """En hızlı ve en güvenli rotayı (t anındaki riske göre) döner."""
    ts = _clamp_time(req.t)
    result = safe_route.compute_routes(
        _state["svc"],
        _state["graph"],
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts,
        lam=req.lam,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    return schemas.RouteResponse(**result)


def _factory() -> FastAPI:
    return app
