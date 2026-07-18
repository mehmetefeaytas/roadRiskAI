"""FastAPI serving katmanı — ÇOKLU BÖLGE (v3 / B1).

`ROADRISK_REGIONS="san_francisco,los_angeles,..."` (virgüllü) ile birden çok
bölge tek süreçte yüklenir; ilk eleman BİRİNCİL bölgedir ve `region` parametresi
verilmeyen istekler ona gider (geri uyumluluk). Her bölge kendi RiskService +
graf + suç katmanı + saat-skor önbelleğini taşır (`RegionState`).

Endpoint'ler (tümü opsiyonel `region=` alır):
- GET  /health /regions /models /segments /weather /crime/meta
- GET  /risk/{id}(+timeline) /hotspots /priority /backtest/summary /report/weekly
- POST /route /route/alternatives /route/departure_scan
"""

from __future__ import annotations

import json
import logging
import os
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from roadrisk.api import schemas
from roadrisk.config import Config, get_config, load_config, resolve_models_dir
from roadrisk.data import weather as weather_mod
from roadrisk.features.crime_index import CrimeIndex
from roadrisk.models import explain as explain_mod
from roadrisk.models.predict import RiskService
from roadrisk.models.stgnn_service import STGNNService
from roadrisk.product import narrate as narrate_mod
from roadrisk.routing import safe_route

if TYPE_CHECKING:
    import geopandas as gpd
    import networkx as nx

logger = logging.getLogger(__name__)

_CACHE_MAX = 64


@dataclass
class RegionState:
    """Bir bölgenin tüm servis durumları (modeller, tablolar, önbellekler)."""

    slug: str
    cfg: Config
    svc: RiskService
    graph: nx.MultiDiGraph
    segments: gpd.GeoDataFrame
    centroids: dict
    weather: pd.DataFrame
    geom: dict
    stgnn: STGNNService | None = None
    crime: object | None = None  # CrimeIndex | CrimeModelService | None
    ksi: object | None = None    # KsiService | None
    score_cache: OrderedDict = field(default_factory=OrderedDict)
    priority_cache: OrderedDict = field(default_factory=OrderedDict)


_regions: dict[str, RegionState] = {}
_primary: str = "san_francisco"


def _r(region: str | None) -> RegionState:
    """Bölge parametresini çözer; None → birincil bölge (geri uyumlu)."""
    if region is None:
        return _regions[_primary]
    st = _regions.get(region)
    if st is None:
        raise HTTPException(
            404, f"Bölge yüklü değil: {region}. Yüklü bölgeler: {sorted(_regions)}"
        )
    return st


def _resolve_time(t: datetime, r: RegionState) -> tuple[pd.Timestamp, str]:
    """İstek zamanını (zaman, mod) çiftine çözer (bölge penceresine göre).

    Modlar (dürüstlük — UI rozetleri bu alandan beslenir):
      * ``replay``   — geçmiş veri penceresi (simüle gerçek zamanlı replay).
      * ``forecast`` — şimdi..+48s: gerçek Open-Meteo TAHMİN havasıyla skorlama.
    """
    cfg = r.cfg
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


def _cache_headers(response: Response, mode: str) -> None:
    """Replay yanıtları değişmez → tarayıcı önbelleği; forecast → no-store."""
    if mode == "replay":
        response.headers["Cache-Control"] = "public, max-age=86400"
    else:
        response.headers["Cache-Control"] = "no-store"


def _scored(r: RegionState, ts: pd.Timestamp) -> pd.DataFrame:
    """t anındaki tüm segment riskleri (bölge-başına saat önbelleği)."""
    key = ts.isoformat()
    cache = r.score_cache
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    scored = r.svc.score_all(ts)
    cache[key] = scored
    if len(cache) > _CACHE_MAX:
        cache.popitem(last=False)
    return scored


def _load_region(slug: str) -> RegionState:
    """Bir bölgenin tüm servislerini yükler (lifespan'dan çağrılır)."""
    import numpy as np

    cfg = load_config(region=slug)
    models_dir = resolve_models_dir(slug, cfg)
    logger.info("[%s] yükleniyor (models_dir=%s)...", slug, models_dir)
    svc = RiskService.load(cfg, models_dir=models_dir)
    graph = safe_route.roads.load_graph(cfg)
    segments = svc.segments.copy()
    segments["geometry"] = segments.geometry.simplify(0.00005)
    cen = svc.segments.geometry.to_crs(3857).centroid.to_crs(4326)
    centroids = dict(
        zip(svc.segments["segment_id"],
            zip(cen.y.to_numpy(), cen.x.to_numpy(), strict=True), strict=True)
    )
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
    wx = weather_mod.fetch_weather(cfg)
    wx_hourly = wx.groupby("time_utc", as_index=False).mean(numeric_only=True)

    try:
        stgnn = STGNNService.load(cfg, models_dir=models_dir)
    except Exception:  # noqa: BLE001
        logger.exception("[%s] STGNN yüklenemedi; yalnızca CatBoost.", slug)
        stgnn = None

    # Suç katmanı: varsayılan İNDEKS; `crime.serve_model: true` ise model.
    crime = None
    if cfg.crime is not None:
        if cfg.crime.serve_model:
            from roadrisk.models.crime_model import CrimeModelService

            try:
                crime = CrimeModelService.load(cfg, svc.segments)
            except Exception:  # noqa: BLE001
                logger.exception("[%s] suç modeli yüklenemedi; indekse düşülüyor.", slug)
        if crime is None:
            crime = CrimeIndex.load(cfg)

    from roadrisk.models.ksi import KsiService

    ksi = KsiService.load(svc, cfg, models_dir=models_dir)

    logger.info(
        "[%s] hazır: %d segment. STGNN=%s, suç=%s, KSI=%s",
        slug, len(segments), stgnn is not None, crime is not None, ksi is not None,
    )
    return RegionState(
        slug=slug, cfg=cfg, svc=svc, graph=graph, segments=segments,
        centroids=centroids, weather=wx_hourly, geom=geom_cache,
        stgnn=stgnn, crime=crime, ksi=ksi,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _primary
    logging.basicConfig(level=logging.INFO)
    slugs = [
        s.strip()
        for s in os.environ.get("ROADRISK_REGIONS", "san_francisco").split(",")
        if s.strip()
    ]
    _primary = slugs[0]
    for slug in slugs:
        try:
            _regions[slug] = _load_region(slug)
        except Exception:  # noqa: BLE001
            logger.exception("Bölge yüklenemedi, atlanıyor: %s", slug)
    if _primary not in _regions:
        raise RuntimeError(f"Birincil bölge yüklenemedi: {_primary}")
    logger.info("Servis hazır: %d bölge (%s).", len(_regions), ", ".join(_regions))
    yield
    _regions.clear()


# orjson: 27k feature'lık GeoJSON serileştirmesi standart json'dan ~5× hızlı.
from fastapi.responses import ORJSONResponse  # noqa: E402

app = FastAPI(
    title="RoadRisk AI", version="0.3.0", lifespan=lifespan,
    default_response_class=ORJSONResponse,
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
# 7.8 MB'lık tüm-şehir GeoJSON yanıtı gzip ile ~0.6 MB'a iner.
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402

app.add_middleware(GZipMiddleware, minimum_size=1024)

# Yerel PMTiles basemap arşivleri (web/tiles/<slug>.pmtiles — `make tiles`).
# StaticFiles Range isteklerini destekler (pmtiles istemcisinin şartı);
# dizin yoksa mount atlanır (raster fallback zinciri devrededir).
from pathlib import Path as _Path  # noqa: E402

from starlette.staticfiles import StaticFiles  # noqa: E402

_TILES_DIR = _Path(__file__).resolve().parents[3] / "web" / "tiles"
if _TILES_DIR.exists():
    app.mount("/tiles", StaticFiles(directory=str(_TILES_DIR)), name="tiles")


@app.get("/health", response_model=schemas.HealthResponse)
def health(region: str | None = Query(None)) -> schemas.HealthResponse:
    r = _r(region)
    return schemas.HealthResponse(
        region=r.cfg.region_name,
        n_segments=len(r.segments),
        date_start=str(r.cfg.date_start),
        date_end=str(r.cfg.date_end),
        crime_layer=r.crime is not None,
        regions_loaded=sorted(_regions),
    )


@app.get("/regions", response_model=schemas.RegionsResponse)
def regions() -> schemas.RegionsResponse:
    """Yüklü bölgeler (arayüz bölge seçici için): merkez/bbox/yetenekler."""
    out = []
    for slug, r in _regions.items():
        models = ["catboost"]
        if r.stgnn is not None:
            models.append("stgnn")
        lat, lon = r.cfg.bbox.centroid
        out.append(
            schemas.RegionInfo(
                key=slug,
                name=r.cfg.region_name,
                primary=slug == _primary,
                n_segments=len(r.segments),
                center={"lat": lat, "lng": lon},
                bbox={
                    "north": r.cfg.bbox.north, "south": r.cfg.bbox.south,
                    "east": r.cfg.bbox.east, "west": r.cfg.bbox.west,
                },
                date_start=str(r.cfg.date_start),
                date_end=str(r.cfg.date_end),
                models=models,
                crime_layer=r.crime is not None,
                ksi=r.ksi is not None,
            )
        )
    out.sort(key=lambda x: not x.primary)
    return schemas.RegionsResponse(primary=_primary, regions=out)


@app.get("/models")
def models(region: str | None = Query(None)) -> dict:
    """Kullanılabilir modeller ve kapsamları (arayüz model seçici için)."""
    r = _r(region)
    out = [{"key": "catboost", "label": "CatBoost — saatlik, tüm ağ", "scope": "all"}]
    if r.stgnn is not None:
        full = getattr(r.stgnn, "scope", "district") == "full"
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
    region: str | None = Query(None),
) -> dict:
    """Verilen bölge/bbox/zaman/model için risk skorlu segment GeoJSON'u.

    `include=crime` → `crime_risk` (bkz. /crime/meta); `mode` alanı replay |
    forecast ayrımını taşır.
    """
    import numpy as np

    r = _r(region)
    ts, mode = _resolve_time(t, r)
    _cache_headers(response, mode)
    if model == "stgnn":
        if r.stgnn is None:
            raise HTTPException(404, "STGNN servisi bu bölgede mevcut değil.")
        scored = r.stgnn.score(ts)
    else:
        scored = _scored(r, ts)

    g = r.geom
    mask = np.ones(len(g["ids"]), dtype=bool)
    if bbox:
        try:
            w, s, e, n = (float(v) for v in bbox.split(","))
        except ValueError as err:
            raise HTTPException(400, "bbox formatı: west,south,east,north") from err
        mask = (g["lon"] >= w) & (g["lon"] <= e) & (g["lat"] >= s) & (g["lat"] <= n)

    wants = set(include.split(",")) if include else set()
    has_interval = "interval" in wants and "risk_lo" in scored.columns
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    prob_map = dict(zip(scored["segment_id"], scored["prob"], strict=True))
    if has_interval:
        lo_map = dict(zip(scored["segment_id"], scored["risk_lo"], strict=True))
        hi_map = dict(zip(scored["segment_id"], scored["risk_hi"], strict=True))
    cmap: dict | None = None
    if "crime" in wants:
        if r.crime is None:
            raise HTTPException(404, "Suç katmanı bu bölgede mevcut değil.")
        cmap = r.crime.risk_by_segment(ts)

    features = []
    idx = np.nonzero(mask)[0]
    for i in idx:
        sid = g["ids"][i]
        risk = risk_map.get(sid)
        if risk is None:  # model kapsamı dışında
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
        "region": r.slug,
        "count": len(features),
        "geojson": {"type": "FeatureCollection", "features": features},
    }


@app.get("/crime/meta")
def crime_meta(region: str | None = Query(None)) -> dict:
    """Suç katmanının yöntem beyanı (indeks veya model — dürüstlük)."""
    r = _r(region)
    if r.crime is None:
        raise HTTPException(404, "Suç katmanı bu bölgede mevcut değil.")
    return r.crime.meta()


def _weather_at(r: RegionState, ts: pd.Timestamp, mode: str = "replay") -> dict:
    wx = r.weather
    row = wx[wx["time_utc"] == ts]
    if row.empty and mode == "forecast":
        try:
            fc = weather_mod.fetch_forecast(r.cfg)
            row = fc[fc["time_utc"] == ts]
        except Exception:  # noqa: BLE001 - ağ hatasında boş dön (uydurma yok)
            logger.exception("Forecast havası alınamadı.")
    if row.empty:
        return {}
    rr = row.iloc[0]
    return {
        c: (None if pd.isna(rr.get(c)) else float(rr.get(c)))
        for c in ["precipitation", "temperature_2m", "wind_speed_10m", "weather_code"]
    }


@app.get("/weather", response_model=schemas.WeatherResponse)
def weather(
    response: Response,
    t: datetime = Query(...),
    region: str | None = Query(None),
) -> schemas.WeatherResponse:
    r = _r(region)
    ts, mode = _resolve_time(t, r)
    _cache_headers(response, mode)
    return schemas.WeatherResponse(
        t=ts.to_pydatetime(), mode=mode, **_weather_at(r, ts, mode)
    )


@app.get("/weather/alerts")
def weather_alerts(
    response: Response,
    t: datetime = Query(...),
    region: str | None = Query(None),
) -> dict:
    """t anındaki hava uyarıları (KURAL tabanlı eşik — tahmin modeli DEĞİL).

    Ham hava değerleri config eşiklerini aşarsa uyarı üretilir. Forecast modunda
    (şimdi..+48s) proaktif; replay'de geçmiş koşulu gösterir.
    """
    r = _r(region)
    ts, mode = _resolve_time(t, r)
    _cache_headers(response, mode)
    alerts = _eval_weather_alerts(_weather_at(r, ts, mode), r.cfg.weather_alerts)
    return {
        "t": ts.isoformat(), "mode": mode, "alerts": alerts,
        "note": "Kural tabanlı eşik uyarısı (config), tahmin modeli değildir.",
    }


def _eval_weather_alerts(wx: dict, wa) -> list[dict]:  # noqa: ANN001 - WeatherAlertsConfig
    """Ham hava değerlerinden eşik-kuralı uyarıları (saf; birim testi edilebilir)."""
    alerts: list[dict] = []
    precip, wind, code = (
        wx.get("precipitation"), wx.get("wind_speed_10m"), wx.get("weather_code")
    )
    if precip is not None and precip >= wa.precip_mm:
        alerts.append({
            "kind": "precip",
            "text": f"Yoğun yağış: {precip:.1f} mm/s (eşik {wa.precip_mm}) — ıslak zemin riski.",
        })
    if wind is not None and wind >= wa.wind_kmh:
        alerts.append({
            "kind": "wind",
            "text": f"Kuvvetli rüzgâr: {wind:.0f} km/s (eşik {wa.wind_kmh:.0f}).",
        })
    if code is not None and code >= wa.storm_weather_code:
        alerts.append({
            "kind": "storm",
            "text": f"Gök gürültülü fırtına (WMO {int(code)}).",
        })
    return alerts


@app.get("/risk/{segment_id}")
def risk(
    response: Response,
    segment_id: str,
    t: datetime = Query(...),
    detail: bool = Query(False),
    region: str | None = Query(None),
) -> dict:
    """Tek segment-zaman için risk skoru + SHAP açıklaması (+ opsiyonel detay)."""
    r = _r(region)
    ts, mode = _resolve_time(t, r)
    _cache_headers(response, mode)
    svc = r.svc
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
    if r.crime is not None:
        resp["crime_risk"] = r.crime.risk(segment_id, ts)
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
            "weather": _weather_at(r, ts),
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
def timeline(
    segment_id: str,
    date: str = Query(..., description="YYYY-MM-DD"),
    region: str | None = Query(None),
) -> dict:
    """Bir günün 24 saati için segment riski (sparkline)."""
    r = _r(region)
    svc = r.svc
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    base = pd.Timestamp(date + "T00:00:00", tz="UTC")
    stamps = [
        _resolve_time((base + pd.Timedelta(hours=h)).to_pydatetime(), r)[0]
        for h in range(24)
    ]
    risks = svc.score_timeline(segment_id, stamps)
    points = [{"hour": h, "risk_score": risks[h]} for h in range(24)]
    return {"segment_id": segment_id, "date": date, "points": points}


@app.get("/risk/{segment_id}/monthly")
def monthly(
    segment_id: str,
    hour: int = Query(18, ge=0, le=23),
    region: str | None = Query(None),
) -> dict:
    """Segmentin veri penceresindeki aylık risk trendi (temsili gün/saat).

    Her ay için ayın 15'i, verilen saatte (varsayılan 18:00 akşam zirvesi) tek
    geçişte skorlanır (`score_timeline`). "Bu koridor kötüleşiyor mu?" sorusu için.
    """
    r = _r(region)
    svc = r.svc
    if segment_id not in set(svc.segments["segment_id"]):
        raise HTTPException(404, f"Segment bulunamadı: {segment_id}")
    lo = pd.Timestamp(r.cfg.date_start, tz="UTC")
    hi = pd.Timestamp(r.cfg.date_end, tz="UTC")
    months = pd.date_range(lo.normalize().replace(day=1), hi, freq="MS", tz="UTC")
    stamps = [m + pd.Timedelta(days=14, hours=hour) for m in months]
    stamps = [min(max(s, lo), hi + pd.Timedelta(hours=23)) for s in stamps]
    risks = svc.score_timeline(segment_id, stamps)
    points = [
        {"month": m.strftime("%Y-%m"), "risk_score": risks[i]}
        for i, m in enumerate(months)
    ]
    return {"segment_id": segment_id, "hour": hour, "points": points}


@app.get("/hotspots")
def hotspots(
    t: datetime = Query(...),
    n: int = Query(20, ge=1, le=100),
    bbox: str | None = Query(None),
    region: str | None = Query(None),
) -> dict:
    """t anındaki en riskli N segment (CatBoost)."""
    r = _r(region)
    ts, _mode = _resolve_time(t, r)
    df = _scored(r, ts)
    cen = r.centroids
    if bbox:
        w, s, e, n_ = (float(v) for v in bbox.split(","))
        mask = df["segment_id"].map(
            lambda sid: (lambda p: p and s <= p[0] <= n_ and w <= p[1] <= e)(cen.get(sid))
        )
        df = df[mask]
    top = df.nlargest(n, "risk_score")
    items = [
        {"segment_id": row.segment_id, "risk_score": int(row.risk_score),
         "lat": cen[row.segment_id][0], "lng": cen[row.segment_id][1]}
        for row in top.itertuples()
        if row.segment_id in cen
    ]
    return {"t": ts.isoformat(), "hotspots": items}


@app.get("/priority")
def priority_endpoint(
    t: datetime = Query(...),
    n: int = Query(20, ge=1, le=100),
    region: str | None = Query(None),
) -> dict:
    """Belediye Top-N öncelik listesi (KSI-ağırlıklı + emerging + önlemler).

    Önlemler kural tabanlıdır (`source: "rule_based"` — model çıktısı DEĞİL).
    """
    from roadrisk.product import priority as priority_mod

    r = _r(region)
    ts, mode = _resolve_time(t, r)
    key = f"{ts.isoformat()}|{n}"
    cache = r.priority_cache
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    payload = priority_mod.top_priorities(
        r.svc, r.ksi, ts, n=n, centroids=r.centroids
    )
    payload["mode"] = mode
    cache[key] = payload
    if len(cache) > 16:
        cache.popitem(last=False)
    return payload


def _region_reports_dir(r: RegionState):
    """Bölgenin rapor dizini: birincil → reports/, diğer → reports/<slug>/."""
    from roadrisk.product.report import REPORTS_DIR

    return REPORTS_DIR if r.slug == _primary else REPORTS_DIR / r.slug


@app.get("/report/weekly")
def weekly_report(region: str | None = Query(None)):  # noqa: ANN201 - FileResponse
    """En son üretilmiş haftalık brifing HTML'ini döner (make report)."""
    from fastapi.responses import FileResponse

    r = _r(region)
    d = _region_reports_dir(r)
    files = sorted(d.glob("briefing_*.html")) if d.exists() else []
    if not files:
        raise HTTPException(
            404, f"{r.cfg.region_name} için brifing yok — "
            f"`ROADRISK_REGION={r.slug} make report`."
        )
    return FileResponse(files[-1], media_type="text/html")


@app.get("/backtest/summary")
def backtest_summary(region: str | None = Query(None)) -> dict:
    """Backtest sonuçları (model vs klasik hotspot). Yoksa 404 + yönerge."""
    r = _r(region)
    path = _region_reports_dir(r) / "backtest.json"
    if not path.exists():
        raise HTTPException(
            404, f"{r.cfg.region_name} için backtest raporu yok — "
            f"`ROADRISK_REGION={r.slug} make backtest`."
        )
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/route", response_model=schemas.RouteResponse)
def route(
    req: schemas.RouteRequest, region: str | None = Query(None)
) -> schemas.RouteResponse:
    """En hızlı + en güvenli (+ persona verilirse USD-maliyetli önerilen) rota."""
    from roadrisk.routing import cost_model

    r = _r(region)
    ts, mode = _resolve_time(req.t, r)
    persona = None
    if req.persona is not None:
        try:
            persona = cost_model.resolve_persona(r.cfg, req.persona)
        except KeyError as err:
            raise HTTPException(422, str(err)) from err
    scored = _scored(r, ts)
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    result = safe_route.compute_routes(
        r.svc, r.graph,
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts, lam=req.lam,
        crime=r.crime, persona=persona, risk_map=risk_map,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    ref_leg = result.get("recommended") or result["safest"]
    segs = ref_leg.get("segments", [])
    result["top_risky"] = sorted(segs, key=lambda s: s["risk_score"], reverse=True)[:5]
    result["mode"] = mode
    return schemas.RouteResponse(**result)


@app.post("/route/alternatives", response_model=schemas.AlternativesResponse)
def route_alternatives(
    req: schemas.RouteRequest, region: str | None = Query(None)
) -> schemas.AlternativesResponse:
    """Pareto rota alternatifleri: operasyon($) vs güvenlik($) cephesi.

    `persona` ZORUNLUDUR; `method: weighted_sum_scan` (dışbükey cephe) beyanı.
    """
    from roadrisk.routing import cost_model

    r = _r(region)
    if req.persona is None:
        raise HTTPException(422, "Alternatifler için persona zorunludur.")
    try:
        persona = cost_model.resolve_persona(r.cfg, req.persona)
    except KeyError as err:
        raise HTTPException(422, str(err)) from err
    ts, mode = _resolve_time(req.t, r)
    scored = _scored(r, ts)
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    result = safe_route.pareto_routes(
        r.svc, r.graph,
        origin=(req.origin.lat, req.origin.lng),
        dest=(req.dest.lat, req.dest.lng),
        t=ts, persona=persona, crime=r.crime, risk_map=risk_map,
    )
    if result is None:
        raise HTTPException(422, "Bu nokta çifti için rota bulunamadı.")
    result["mode"] = mode
    return schemas.AlternativesResponse(**result)


@app.post("/route/departure_scan", response_model=schemas.DepartureScanResponse)
def departure_scan(
    req: schemas.DepartureScanRequest, region: str | None = Query(None)
) -> schemas.DepartureScanResponse:
    """Kalkış saati taraması: pencere içindeki her adımda rota metrikleri."""
    from roadrisk.routing import cost_model

    r = _r(region)
    persona = None
    if req.persona is not None:
        try:
            persona = cost_model.resolve_persona(r.cfg, req.persona)
        except KeyError as err:
            raise HTTPException(422, str(err)) from err

    points: list[schemas.DeparturePoint] = []
    for h in range(0, req.window_h + 1, req.step_h):
        t_raw = pd.Timestamp(req.start_t) + pd.Timedelta(hours=h)
        ts, mode = _resolve_time(t_raw.to_pydatetime(), r)
        scored = _scored(r, ts)
        risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
        result = safe_route.compute_routes(
            r.svc, r.graph,
            origin=(req.origin.lat, req.origin.lng),
            dest=(req.dest.lat, req.dest.lng),
            t=ts, lam=req.lam,
            crime=r.crime, persona=persona, risk_map=risk_map,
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
    worst = max(points, key=_objective)
    unit = "maliyet ($)" if persona is not None else "risk maruziyeti"
    first = points[0]
    best_hh = pd.Timestamp(best.t).strftime("%H:%M")
    worst_hh = pd.Timestamp(worst.t).strftime("%H:%M")
    first_obj, best_obj, worst_obj = _objective(first), _objective(best), _objective(worst)
    # Pencere içi en iyi–en kötü yayılımı (yalnız gerçek taranan değerlerden).
    spread = (
        100.0 * (worst_obj - best_obj) / worst_obj if worst_obj > 0 else 0.0
    )
    if best.t == first.t or first_obj <= best_obj:
        recommendation = (
            f"Seçili kalkış saati ({best_hh} UTC) taranan pencerede en düşük {unit}. "
            f"En riskli saat {worst_hh} UTC olurdu; en iyi ile arasında %{spread:.0f} fark var."
        )
    else:
        pct = 100.0 * (first_obj - best_obj) / first_obj if first_obj > 0 else 0.0
        recommendation = (
            f"En düşük {unit} {best_hh} UTC'de; ilk saate göre %{pct:.0f} daha düşük. "
            f"Pencerenin en riskli saati {worst_hh} UTC (en iyiden %{spread:.0f} yüksek). "
            f"Yükü {best_hh}'e kaydırmak {unit}ini azaltır."
        )
    return schemas.DepartureScanResponse(
        points=points, best_departure=best,
        objective="total_cost_usd" if persona is not None else "risk_exposure",
        recommendation=recommendation,
    )


@app.post("/narrate", response_model=schemas.NarrateResponse)
def narrate_facts(req: schemas.NarrateRequest) -> schemas.NarrateResponse:
    """Gerçek model sayılarını (facts) Türkçe düzyazıya çevirir (NARRATION).

    LLM açık ve çıktı sayısal doğrulamadan geçerse `source` model adını taşır;
    aksi halde `fallback=true` + deterministik şablon metni döner. Bu endpoint
    KENDİ sayısını üretmez — yalnız çağıranın verdiği gerçek değerleri anlatır.
    """
    text = narrate_mod.narrate(req.kind, req.facts)
    if text is not None:
        return schemas.NarrateResponse(text=text, source=get_config().narration.model)
    return schemas.NarrateResponse(
        text=narrate_mod.deterministic_summary(req.facts),
        source="deterministic",
        fallback=True,
    )


@app.post("/route/batch", response_model=schemas.BatchPlanResponse)
def route_batch(
    req: schemas.BatchPlanRequest,
    response: Response,
    region: str | None = Query(None),
) -> schemas.BatchPlanResponse:
    """Toplu teslimat planı: depo + N durak (≤500) risk-maliyet dengesiyle sıralanır.

    Sıralama sezgiseldir (en-yakın-komşu + 2-opt); `method: "nn_2opt"` beyanı —
    optimal tur garanti edilmez. `persona` zorunludur (USD maliyet sıralaması).
    """
    from roadrisk.routing import batch_plan, cost_model

    r = _r(region)
    try:
        persona = cost_model.resolve_persona(r.cfg, req.persona)
    except KeyError as err:
        raise HTTPException(422, str(err)) from err
    ts, mode = _resolve_time(req.t, r)
    _cache_headers(response, mode)
    scored = _scored(r, ts)
    risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
    try:
        result = batch_plan.plan_batch(
            r.svc, r.graph,
            depot=(req.depot.lat, req.depot.lng),
            stops=[(s.lat, s.lng) for s in req.stops],
            t=ts, persona=persona, crime=r.crime, risk_map=risk_map,
        )
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    if result is None:
        raise HTTPException(422, "Bu nokta kümesi için tam rota kurulamadı (ulaşılamaz durak?).")
    result["mode"] = mode
    return schemas.BatchPlanResponse(**result)


def _nearest_segment(r: RegionState, lat: float, lng: float) -> str | None:
    """Verilen koordinata en yakın segment (centroid öklit mesafesi)."""
    best, best_d = None, float("inf")
    for sid, (clat, clng) in r.centroids.items():
        d = (clat - lat) ** 2 + (clng - lng) ** 2
        if d < best_d:
            best, best_d = sid, d
    return best


def _resolve_pricing_segments(
    r: RegionState, req: schemas.PricingExposureRequest, ts: pd.Timestamp
) -> tuple[list[str], str]:
    """İstekten segment listesini çözer: segment_ids | route | address."""
    if req.segment_ids:
        valid = set(r.svc.segments["segment_id"])
        missing = [s for s in req.segment_ids if s not in valid]
        if missing:
            raise HTTPException(404, f"Segment bulunamadı: {missing[:5]}")
        return req.segment_ids, "segment_ids"
    if req.origin is not None and req.dest is not None:
        scored = _scored(r, ts)
        risk_map = dict(zip(scored["segment_id"], scored["risk_score"], strict=True))
        result = safe_route.compute_routes(
            r.svc, r.graph,
            origin=(req.origin.lat, req.origin.lng),
            dest=(req.dest.lat, req.dest.lng),
            t=ts, crime=r.crime, risk_map=risk_map,
        )
        if result is None:
            raise HTTPException(422, "Rota bulunamadı (maruziyet için).")
        seg_ids = [s["segment_id"] for s in result["fastest"]["segments"]]
        return seg_ids, "route"
    if req.address is not None:
        sid = _nearest_segment(r, req.address.lat, req.address.lng)
        if sid is None:
            raise HTTPException(422, "Adrese yakın segment bulunamadı.")
        return [sid], "address"
    raise HTTPException(422, "segment_ids | address | (origin+dest) verilmeli.")


@app.post("/pricing/exposure", response_model=schemas.PricingExposureResponse)
def pricing_exposure(
    req: schemas.PricingExposureRequest,
    response: Response,
    region: str | None = Query(None),
) -> schemas.PricingExposureResponse:
    """Adres/rota/segment listesi → yıllık risk maruziyeti + USD prim tahmini.

    Maruziyet gerçek modelden (zaman-ağırlıklı ızgara); prim config aktüeryal
    varsayımlarıyla (base_rate + risk_load·maruziyet·profil) — yanıtta beyan.
    """
    from roadrisk.models import pricing as pricing_mod

    r = _r(region)
    ts, mode = _resolve_time(req.t, r)
    _cache_headers(response, mode)
    seg_ids, resolved_from = _resolve_pricing_segments(r, req, ts)
    exp = pricing_mod.annual_exposure(r.svc, seg_ids, r.cfg)
    pr = pricing_mod.price_policy(exp["total_exposure_km"], r.cfg, req.profile)
    return schemas.PricingExposureResponse(
        **exp, pricing=pr, resolved_from=resolved_from, mode=mode
    )


@app.post("/pricing/claim", response_model=schemas.PricingClaimResponse)
def pricing_claim(
    req: schemas.PricingClaimRequest,
    response: Response,
    region: str | None = Query(None),
) -> schemas.PricingClaimResponse:
    """Hasar bağlamı: bildirilen yer-zamanın risk skoru + ağ persentili + bandı."""
    from roadrisk.models import pricing as pricing_mod

    r = _r(region)
    ts, mode = _resolve_time(req.t, r)
    _cache_headers(response, mode)
    sid = req.segment_id
    if sid is None and req.address is not None:
        sid = _nearest_segment(r, req.address.lat, req.address.lng)
    if sid is None:
        raise HTTPException(422, "segment_id veya address verilmeli.")
    try:
        ctx = pricing_mod.claim_context(r.svc, sid, ts)
    except KeyError as err:
        raise HTTPException(404, f"Segment bulunamadı: {sid}") from err
    ctx["mode"] = mode
    return schemas.PricingClaimResponse(**ctx)


@app.post("/simulate", response_model=schemas.SimulateResponse)
def simulate(
    req: schemas.SimulateRequest,
    response: Response,
    region: str | None = Query(None),
) -> schemas.SimulateResponse:
    """Müdahale simülasyonu (what-if): seçili segmentlere yol tasarımı değişikliği
    (hız limiti / yol tipi / şerit) uygulanınca risk nasıl değişir?

    Modeli karşı-olgu (counterfactual) girdiyle yeniden skorlar; ÖNCE/SONRA farkını
    döner. Çıktı GÖRELİDİR (risk = kalibre P(kaza) 0-100, KSI = yüzdelik) —
    "önlenen kaza/can" gibi mutlak sayı ÜRETİLMEZ (dürüstlük kuralı).
    """
    r = _r(region)
    ts, mode = _resolve_time(req.t, r)
    _cache_headers(response, mode)
    svc = r.svc

    changes = req.overrides.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(
            422, "En az bir değişiklik alanı verilmeli (maxspeed_kph/highway/lanes)."
        )
    valid = set(svc.segments["segment_id"])
    missing = [s for s in req.segment_ids if s not in valid]
    if missing:
        raise HTTPException(404, f"Segment bulunamadı: {missing[:5]}")

    overrides_map = {sid: changes for sid in req.segment_ids}
    before = svc.score(req.segment_ids, ts).set_index("segment_id")
    after = svc.score(req.segment_ids, ts, overrides_map).set_index("segment_id")

    ksi_b = ksi_a = None
    if r.ksi is not None:
        ksi_b = r.ksi.score(req.segment_ids, ts).set_index("segment_id")["ksi_score"]
        ksi_a = (
            r.ksi.score(req.segment_ids, ts, overrides_map)
            .set_index("segment_id")["ksi_score"]
        )

    lengths = (
        svc.segments.set_index("segment_id")["length_m"]
        .reindex(req.segment_ids)
        .fillna(0.0)
    )

    segs: list[schemas.SimSegment] = []
    exp_before = exp_after = 0.0
    ksi_deltas: list[int] = []
    for sid in req.segment_ids:
        rb, ra = int(before.at[sid, "risk_score"]), int(after.at[sid, "risk_score"])
        km = float(lengths[sid]) / 1000.0
        exp_before += (rb / 100.0) * km
        exp_after += (ra / 100.0) * km
        kb = int(ksi_b[sid]) if ksi_b is not None else None
        ka = int(ksi_a[sid]) if ksi_a is not None else None
        kd = (ka - kb) if (kb is not None and ka is not None) else None
        if kd is not None:
            ksi_deltas.append(kd)
        segs.append(
            schemas.SimSegment(
                segment_id=sid,
                before=schemas.SimScore(
                    risk_score=rb, prob=float(before.at[sid, "prob"]), ksi_score=kb
                ),
                after=schemas.SimScore(
                    risk_score=ra, prob=float(after.at[sid, "prob"]), ksi_score=ka
                ),
                risk_delta=ra - rb,
                ksi_delta=kd,
            )
        )

    n = len(segs)
    mean_b = sum(s.before.risk_score for s in segs) / n
    mean_a = sum(s.after.risk_score for s in segs) / n
    summary = schemas.SimSummary(
        n_segments=n,
        mean_risk_before=round(mean_b, 1),
        mean_risk_after=round(mean_a, 1),
        mean_risk_delta=round(mean_a - mean_b, 1),
        risk_exposure_before=round(exp_before, 2),
        risk_exposure_after=round(exp_after, 2),
        risk_exposure_delta=round(exp_after - exp_before, 2),
        mean_ksi_delta=(
            round(sum(ksi_deltas) / len(ksi_deltas), 1) if ksi_deltas else None
        ),
    )
    return schemas.SimulateResponse(
        segments=segs, summary=summary, mode=mode, overrides=changes
    )


# ---------------------------------------------------------------------------
# İstek-üzerine rapor motoru (her panel için zengin standalone HTML rapor).
#
# DÜRÜSTLÜK: rapor gövdesi istemci sayılarına GÜVENMEZ — ilgili compute
# endpoint'ini/servisini YENİDEN çağırıp sonucu sunucuda hesaplar, ardından
# `product.reports.render` ile HTML üretir. Üretilen her rapor bölgenin
# `reports/<slug>/generated/` arşivine yazılır (arşiv paneli).
# ---------------------------------------------------------------------------

def _parse_report_dt(value: object) -> datetime:
    """Rapor params'ındaki ISO zaman metnini datetime'a çevirir."""
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _build_report_ctx(kind: str, params: dict, region: str | None) -> dict:
    """kind'e uygun rapor context'ini SUNUCUDA YENİDEN HESAPLAYARAK kurar."""
    scratch = Response()  # bazı handler'lar Cache-Control için Response ister
    if kind == "route":
        return route(schemas.RouteRequest(**params), region).model_dump()
    if kind == "batch":
        return route_batch(schemas.BatchPlanRequest(**params), scratch, region).model_dump()
    if kind == "pricing":
        return pricing_exposure(
            schemas.PricingExposureRequest(**params), scratch, region
        ).model_dump()
    if kind == "claim":
        return pricing_claim(
            schemas.PricingClaimRequest(**params), scratch, region
        ).model_dump()
    if kind == "simulate":
        return simulate(schemas.SimulateRequest(**params), scratch, region).model_dump()
    if kind == "backtest":
        return backtest_summary(region)
    if kind == "segment":
        sid = params["segment_id"]
        ts = _parse_report_dt(params["t"])
        ctx = risk(scratch, sid, ts, True, region)
        ctx["monthly"] = monthly(sid, int(params.get("hour", 18)), region)
        return ctx
    if kind == "compare":
        ids = params["segment_ids"]
        if not ids or len(ids) < 2:
            raise HTTPException(422, "Karşılaştırma için en az 2 segment_id gerekli.")
        ts = _parse_report_dt(params["t"])
        segs = [risk(scratch, sid, ts, False, region) for sid in ids]
        return {"segments": segs, "t": segs[0]["t"], "mode": segs[0]["mode"]}
    if kind == "executive":
        ts = _parse_report_dt(params["t"])
        payload = priority_endpoint(ts, int(params.get("n", 20)), region)
        items = payload.get("items", [])
        try:
            bt = backtest_summary(region)
        except HTTPException:
            bt = None
        try:
            wx = weather_alerts(scratch, ts, region).get("alerts", [])
        except HTTPException:
            wx = []
        return {
            "items": items,
            "emerging": [it for it in items if it.get("emerging")],
            "ranking": payload.get("ranking"),
            "t": payload.get("t"),
            "mode": payload.get("mode", "replay"),
            "backtest": bt,
            "weather_alerts": wx,
        }
    raise HTTPException(422, f"Bilinmeyen rapor türü: {kind}")


@app.post("/report/render")
def report_render(
    req: schemas.ReportRenderRequest, region: str | None = Query(None)
):  # noqa: ANN201 - HTMLResponse
    """Bir panelin gerçek çıktısından zengin HTML rapor üretir + arşive yazar.

    Sonuç sunucuda yeniden hesaplanır (dürüstlük); LLM açıksa bölümlü doğal dil
    özeti eklenir, kapalıysa deterministik bölümlü metne düşülür.
    """
    from fastapi.responses import HTMLResponse

    from roadrisk.product import reports as reports_mod

    r = _r(region)
    if req.kind not in reports_mod.REPORT_TITLES:
        raise HTTPException(422, f"Bilinmeyen rapor türü: {req.kind}")
    try:
        ctx = _build_report_ctx(req.kind, req.params, region)
    except (KeyError, TypeError, ValueError) as err:
        raise HTTPException(422, f"Geçersiz rapor parametreleri: {err}") from err

    now = datetime.now()
    out_dir = _region_reports_dir(r) / "generated"
    out_path = out_dir / f"report_{req.kind}_{now.strftime('%Y%m%d-%H%M%S')}.html"
    html = reports_mod.render(
        req.kind, ctx, r.cfg,
        generated_at=now.strftime("%Y-%m-%d %H:%M"), out_path=out_path,
    )
    return HTMLResponse(content=html)


@app.get("/report/list")
def report_list(region: str | None = Query(None)) -> list[schemas.ReportListItem]:
    """Bölgenin üretilmiş rapor arşivini listeler (en yeni önce)."""
    from roadrisk.product import reports as reports_mod

    r = _r(region)
    d = _region_reports_dir(r) / "generated"
    if not d.exists():
        return []
    out: list[schemas.ReportListItem] = []
    for f in sorted(d.glob("report_*.html"), key=lambda p: p.stat().st_mtime, reverse=True):
        parts = f.stem.split("_")
        kind = parts[1] if len(parts) > 2 else "?"
        out.append(schemas.ReportListItem(
            name=f.name,
            kind=kind,
            created=datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            title=reports_mod.REPORT_TITLES.get(kind, kind),
        ))
    return out


@app.get("/report/open/{name}")
def report_open(name: str, region: str | None = Query(None)):  # noqa: ANN201 - FileResponse
    """Arşivdeki kayıtlı bir raporu sunar (path-traversal korumalı)."""
    from fastapi.responses import FileResponse

    r = _r(region)
    if "/" in name or "\\" in name or ".." in name or not name.endswith(".html"):
        raise HTTPException(400, "Geçersiz dosya adı.")
    d = _region_reports_dir(r) / "generated"
    path = d / name
    if not path.exists() or path.parent.resolve() != d.resolve():
        raise HTTPException(404, "Rapor bulunamadı.")
    return FileResponse(path, media_type="text/html")
