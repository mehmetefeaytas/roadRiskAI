"""Faz 4: Spatio-temporal graph sinir ağı (STGNN) — risk propagasyonu.

Bir alt-graf (SF merkez koridoru) üzerinde GÜNLÜK snapshot'larla mekânsal-zamansal
bir model kurar: düğüm = segment, kenar = kavşak komşuluğu, düğüm öznitelikleri =
günlük hava + statik yol + sızıntı-güvenli tarihsel. Amaç, riskin komşu segmentlere
zaman içinde YAYILMASINI (propagation) yakalamak.

Model: iki GCN katmanı (mekânsal, her gün) + GRU (zamansal) + doğrusal baş.

Colab: `export_for_colab` bir `.pt` demeti üretir; `notebooks/04_stgnn_colab.ipynb`
bunu Drive'dan yükleyip A100'de eğitir. Buradaki yerel eğitim CPU'da çalışacak
kadar küçüktür ve CatBoost ile dürüst bir karşılaştırma üretir.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from roadrisk.config import Config, get_config
from roadrisk.models import predict as predict_mod

if TYPE_CHECKING:
    import geopandas as gpd

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLE_FILE = "stgnn_bundle.pt"
WEIGHTS_FILE = "stgnn_weights.pt"

# Serving/yerel alt-graf: SF merkez koridoru (~1073 segment) — CPU'da hızlı eğitim +
# API başlangıcında hızlı çıkarım. NOT: A100 benchmark koşusu (colab_full.py) daha büyük
# 6725-segment kutuyu kullandı; reports/stgnn_vs_catboost.md o koşuyu kaydeder.
DISTRICT = {"north": 37.798, "south": 37.778, "east": -122.404, "west": -122.424}

# Statik yol öznitelikleri (günden bağımsız).
_STATIC_FEATS = ["length_m", "maxspeed_kph", "sinuosity", "junction_degree", "oneway"]
# Günlük hava öznitelikleri (saatlikten agregasyon).
_WX_FEATS = ["precipitation", "rain", "snowfall", "temperature_2m", "wind_speed_10m"]


# --------------------------------------------------------------------------- #
# Alt-graf + ST veri seti
# --------------------------------------------------------------------------- #


def _district_segments(
    segments: gpd.GeoDataFrame, district: dict | None = None
) -> gpd.GeoDataFrame:
    """`district` bbox içinde merkezi olan segmentleri seçer.

    ``district=None`` → filtre YOK (tüm ağ; A100 tüm-ağ checkpoint'leri için).
    Parametre verilmezse modül varsayılanı `DISTRICT` kullanılır (geri uyumlu).
    """
    if district is None:
        return segments.reset_index(drop=True)
    centroids = segments.geometry.to_crs(3857).centroid.to_crs(4326)
    cx = centroids.x
    cy = centroids.y
    mask = (
        (cy >= district["south"]) & (cy <= district["north"])
        & (cx >= district["west"]) & (cx <= district["east"])
    )
    return segments[mask].reset_index(drop=True)


def _adjacency(sub: gpd.GeoDataFrame) -> np.ndarray:
    """Segmentler bir kavşak düğümünü paylaşıyorsa komşu (COO edge_index [2, E])."""
    node_index = {sid: i for i, sid in enumerate(sub["segment_id"])}
    node_to_segs: dict[int, list[int]] = defaultdict(list)
    for _, row in sub.iterrows():
        idx = node_index[row["segment_id"]]
        node_to_segs[row["u"]].append(idx)
        node_to_segs[row["v"]].append(idx)

    edges: set[tuple[int, int]] = set()
    for seg_list in node_to_segs.values():
        for a in seg_list:
            for b in seg_list:
                if a != b:
                    edges.add((a, b))
    if not edges:
        return np.zeros((2, 0), dtype=np.int64)
    return np.array(sorted(edges), dtype=np.int64).T


def _daily_weather(cfg: Config) -> pd.DataFrame:
    """Saatlik havayı günlük agregaya indirger (yerel gün)."""
    from roadrisk.data import weather as weather_mod

    wx = weather_mod.fetch_weather(cfg).copy()
    local = wx["time_utc"].dt.tz_convert("America/Los_Angeles")
    wx["date"] = local.dt.date
    agg = {c: "mean" for c in _WX_FEATS if c in wx.columns}
    return wx.groupby("date", as_index=False).agg(agg)


# Geri uyumluluk için nöbetçi: build_st_dataset(district=None) "tüm ağ" demek
# olduğundan, "parametre verilmedi → modül DISTRICT'i" ayrımı nöbetçiyle yapılır.
_DISTRICT_DEFAULT = object()


def build_st_dataset(cfg: Config | None = None, district: dict | None = _DISTRICT_DEFAULT) -> dict:  # type: ignore[assignment]
    """Alt-graf (veya `district=None` ile TÜM AĞ) için günlük ST veri seti.

    Dönüş: edge_index [2,E], x [T,N,F], y [T,N], segment_ids, dates, feature_names.
    """
    cfg = cfg or get_config()
    segments = predict_mod._load_segments(cfg)
    matched = predict_mod._load_matched(cfg)

    if district is _DISTRICT_DEFAULT:
        district = DISTRICT
    sub = _district_segments(segments, district)
    seg_ids = sub["segment_id"].tolist()
    seg_index = {sid: i for i, sid in enumerate(seg_ids)}
    n_nodes = len(seg_ids)
    edge_index = _adjacency(sub)
    logger.info("Alt-graf: %d segment, %d yönlü komşuluk kenarı", n_nodes, edge_index.shape[1])

    dates = pd.date_range(cfg.date_start, cfg.date_end, freq="D").date
    t_steps = len(dates)
    date_to_t = {d: i for i, d in enumerate(dates)}
    daily_wx = _daily_weather(cfg).set_index("date")

    static = sub[_STATIC_FEATS].copy()
    static["oneway"] = static["oneway"].astype(float)
    static = static.fillna(static.median(numeric_only=True)).to_numpy(dtype=np.float32)

    # Günlük kaza hedefleri.
    y = np.zeros((t_steps, n_nodes), dtype=np.float32)
    m = matched[matched["segment_id"].isin(seg_index)].copy()
    if len(m):
        m_dates = m["crash_dt_utc"].dt.tz_convert("America/Los_Angeles").dt.date
        for sid, d in zip(m["segment_id"], m_dates, strict=True):
            if d in date_to_t:
                y[date_to_t[d], seg_index[sid]] = 1.0

    # Sızıntı-güvenli tarihsel: segment başına kaza gün-indeksleri.
    seg_crash_t: dict[int, np.ndarray] = {}
    if len(m):
        for sid, grp in m.groupby("segment_id"):
            arr = np.sort(
                np.array(
                    [date_to_t.get(d, -1)
                     for d in grp["crash_dt_utc"].dt.tz_convert(
                         "America/Los_Angeles").dt.date],
                    dtype=np.int64,
                )
            )
            seg_crash_t[seg_index[sid]] = arr[arr >= 0]

    feature_names = _STATIC_FEATS + _WX_FEATS + [
        "dow", "is_weekend", "is_holiday", "hist_crash_30d",
    ]
    n_feats = len(feature_names)
    x = np.zeros((t_steps, n_nodes, n_feats), dtype=np.float32)

    import holidays

    us_holidays = holidays.US(
        years=list(range(cfg.date_start.year, cfg.date_end.year + 1))
    )
    n_static, n_wx = len(_STATIC_FEATS), len(_WX_FEATS)

    for ti, d in enumerate(dates):
        x[ti, :, :n_static] = static
        if d in daily_wx.index:
            x[ti, :, n_static:n_static + n_wx] = daily_wx.loc[d, _WX_FEATS].to_numpy(
                dtype=np.float32
            )
        base = n_static + n_wx
        dow = d.weekday()
        x[ti, :, base] = dow
        x[ti, :, base + 1] = float(dow >= 5)
        x[ti, :, base + 2] = float(d in us_holidays)
        for node, tarr in seg_crash_t.items():
            x[ti, node, base + 3] = int(np.sum((tarr < ti) & (tarr >= ti - 30)))

    return {
        "edge_index": edge_index,
        "x": x,
        "y": y,
        "segment_ids": seg_ids,
        "dates": [str(d) for d in dates],
        "feature_names": feature_names,
    }


def export_colab_inputs(cfg: Config | None = None) -> list[Path]:
    """Colab A100 koşusu için KÜÇÜK girdi parquet'lerini yazar (dev tensör değil).

    `notebooks/colab_full.py` bunları Colab'a yükleyip ST veri setini VM'de kurar.
    Üretilen: segments_stgnn.parquet (seg_lat/lon + statik, geometrisiz),
    matched_stgnn.parquet (segment_id + crash_dt_utc), weather.parquet.
    """
    cfg = cfg or get_config()
    out = cfg.paths.resolved("processed")
    segs = predict_mod._load_segments(cfg)
    cen = segs.geometry.to_crs(3857).centroid.to_crs(4326)
    cols = ["segment_id", "u", "v", "length_m", "maxspeed_kph", "sinuosity",
            "junction_degree"]
    df = segs[cols].copy()
    df["oneway"] = segs["oneway"].astype(int)
    df["seg_lat"] = cen.y.to_numpy()
    df["seg_lon"] = cen.x.to_numpy()
    p1 = out / "segments_stgnn.parquet"
    df.to_parquet(p1)

    matched = predict_mod._load_matched(cfg)
    p2 = out / "matched_stgnn.parquet"
    matched[["segment_id", "crash_dt_utc"]].to_parquet(p2)

    from roadrisk.data import weather as weather_mod

    p3 = out / "weather.parquet"
    weather_mod.fetch_weather(cfg).to_parquet(p3)

    logger.info("Colab girdi dosyaları yazıldı: %s", [p.name for p in (p1, p2, p3)])
    return [p1, p2, p3]


def export_for_colab(cfg: Config | None = None) -> Path:
    """ST veri setini Colab'a yüklenecek `.pt` demeti olarak kaydeder."""
    import torch

    cfg = cfg or get_config()
    data = build_st_dataset(cfg)
    out = cfg.paths.resolved("processed") / BUNDLE_FILE
    torch.save(
        {
            "edge_index": torch.tensor(data["edge_index"], dtype=torch.long),
            "x": torch.tensor(data["x"], dtype=torch.float32),
            "y": torch.tensor(data["y"], dtype=torch.float32),
            "segment_ids": data["segment_ids"],
            "dates": data["dates"],
            "feature_names": data["feature_names"],
        },
        out,
    )
    logger.info(
        "Colab demeti yazıldı: %s (T=%d, N=%d, F=%d)",
        out, data["x"].shape[0], data["x"].shape[1], data["x"].shape[2],
    )
    return out


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #


def build_model(in_feats: int, hidden: int = 32):
    """Kompakt STGNN: 2× GCN (mekânsal) + GRU (zamansal) + doğrusal baş."""
    import torch
    from torch import nn
    from torch_geometric.nn import GCNConv

    class STGNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.gcn1 = GCNConv(in_feats, hidden)
            self.gcn2 = GCNConv(hidden, hidden)
            self.gru = nn.GRU(hidden, hidden, batch_first=True)
            self.head = nn.Linear(hidden, 1)
            self.act = nn.ReLU()

        def forward(self, x, edge_index):  # x: [T, N, F]
            t_steps = x.shape[0]
            spatial = []
            for t in range(t_steps):
                h = self.act(self.gcn1(x[t], edge_index))
                h = self.act(self.gcn2(h, edge_index))
                spatial.append(h)
            seq = torch.stack(spatial, dim=1)  # [N, T, hidden]
            out, _ = self.gru(seq)
            return self.head(out).squeeze(-1)  # [N, T]

    return STGNN()


def train_local(cfg: Config | None = None, epochs: int = 40, hidden: int = 32) -> dict:
    """Yerelde (CPU) küçük ölçekli STGNN eğitir ve CatBoost ile karşılaştırır.

    Zamansal split: son %20 gün test. Dürüst PR-AUC karşılaştırması üretir ve
    `reports/stgnn_vs_catboost.md`'ye yazar. Ağırlıklar `models/`'e kaydedilir.
    """
    import torch
    from sklearn.metrics import average_precision_score
    from torch import nn

    cfg = cfg or get_config()
    torch.manual_seed(cfg.random_seed)
    data = build_st_dataset(cfg)
    x = torch.tensor(data["x"])
    y = torch.tensor(data["y"])
    edge_index = torch.tensor(data["edge_index"], dtype=torch.long)
    t_steps, _, n_feats = x.shape

    split = int(t_steps * 0.8)
    mean = x[:split].reshape(-1, n_feats).mean(0)
    std = x[:split].reshape(-1, n_feats).std(0).clamp_min(1e-6)
    x = (x - mean) / std

    model = build_model(n_feats, hidden)
    pos_weight = torch.tensor([(y[:split] == 0).sum() / (y[:split].sum() + 1e-6)])
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    opt = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=1e-4)

    train_mask = torch.zeros(t_steps, dtype=torch.bool)
    train_mask[:split] = True

    model.train(True)
    for ep in range(epochs):
        opt.zero_grad()
        logits_t = model(x, edge_index).T  # [T, N]
        loss = loss_fn(logits_t[train_mask], y[train_mask])
        loss.backward()
        opt.step()
        if (ep + 1) % 10 == 0:
            logger.info("epoch %d/%d loss=%.4f", ep + 1, epochs, loss.item())

    model.train(False)
    with torch.no_grad():
        probs = torch.sigmoid(model(x, edge_index)).T  # [T, N]
    y_test = y[split:].reshape(-1).numpy()
    p_test = probs[split:].reshape(-1).numpy()
    stgnn_pr = float(average_precision_score(y_test, p_test)) if y_test.sum() else float("nan")

    cat_pr = _catboost_daily_baseline(data, split)

    # Serving için tam checkpoint (çıkarımda birebir yeniden kurulabilsin).
    (REPO_ROOT / "models").mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "mean": mean.cpu(),
            "std": std.cpu(),
            "segment_ids": data["segment_ids"],
            "feature_names": data["feature_names"],
            "dates": data["dates"],
            "hidden": hidden,
            "district": DISTRICT,
        },
        REPO_ROOT / "models" / WEIGHTS_FILE,
    )
    base_rate = float(y_test.mean())
    n_pos_test = int(y_test.sum())
    _write_comparison(stgnn_pr, cat_pr, base_rate, n_pos_test, x.shape[1], t_steps, cfg)
    logger.info(
        "STGNN PR-AUC=%.4f | CatBoost(günlük)=%.4f | taban=%.4f",
        stgnn_pr, cat_pr, base_rate,
    )
    return {"stgnn_pr_auc": stgnn_pr, "catboost_pr_auc": cat_pr, "base_rate": base_rate}


def _catboost_daily_baseline(data: dict, split: int) -> float:
    """Aynı düğüm-gün özniteliklerinde CatBoost (komşuluk sinyali olmadan)."""
    from catboost import CatBoostClassifier
    from sklearn.metrics import average_precision_score

    x = data["x"]
    y = data["y"]
    _, _, n_feats = x.shape
    model = CatBoostClassifier(
        iterations=300, depth=6, learning_rate=0.05,
        auto_class_weights="Balanced", verbose=False,
    )
    model.fit(x[:split].reshape(-1, n_feats), y[:split].reshape(-1))
    p = model.predict_proba(x[split:].reshape(-1, n_feats))[:, 1]
    y_te = y[split:].reshape(-1)
    return float(average_precision_score(y_te, p)) if y_te.sum() else float("nan")


def _write_comparison(
    stgnn_pr: float, cat_pr: float, base_rate: float,
    n_pos_test: int, n_nodes: int, t_steps: int, cfg: Config,
) -> None:
    # NOT: A100 benchmark raporu (stgnn_vs_catboost.md) korunur; yerel koşu ayrı dosyaya.
    path = REPO_ROOT / "reports" / "stgnn_local.md"
    path.parent.mkdir(parents=True, exist_ok=True)

    def lift(v: float) -> str:
        return f"{v / base_rate:.1f}×" if base_rate > 0 else "—"

    lines = [
        "# Faz 4 — STGNN vs CatBoost (aynı alt-graf, günlük, aynı split)",
        "",
        f"- Alt-graf: SF merkez koridoru, **{n_nodes} segment**, {t_steps} gün.",
        f"- Split: son %20 gün test (H1 2023). Test pozitif: **{n_pos_test} "
        f"segment-gün** (taban oran {base_rate:.2e}).",
        "",
        "| Model | PR-AUC | Taban üstü lift |",
        "|---|---|---|",
        f"| STGNN (mekânsal+zamansal) | {stgnn_pr:.4f} | {lift(stgnn_pr)} |",
        f"| CatBoost (komşuluksuz, günlük) | {cat_pr:.4f} | {lift(cat_pr)} |",
        "",
        "## ⚠️ Dürüst yorum — bu YEREL çalıştırma göstergesel DEĞİL",
        f"- **Günlük × tek-segment kaza aşırı seyrektir**: {n_nodes} segmentte test "
        f"penceresinde yalnızca {n_pos_test} pozitif segment-gün var. Bu ölçekte "
        "PR-AUC her iki modelde de düşük/gürültülüdür — anlamlı bir mimari "
        "karşılaştırması vermez. Sayılar UYDURULMAMIŞTIR; olduğu gibi raporlanır.",
        "- STGNN'in asıl değeri (komşu segmentlere risk **propagasyonu**) daha büyük "
        "alt-graf, daha çok epoch ve daha yoğun hedef formülasyonuyla değerlendirilir: "
        "`notebooks/04_stgnn_colab.ipynb` (A100). CU/süre notu README Faz 4'e eklenir.",
        "- Günlük çözünürlük, saatlik CatBoost baseline'ından (Faz 3) farklıdır; bu "
        "tablo SADECE aynı günlük alt-graf görevinde iki mimariyi karşılaştırır.",
        "- Bu yerel koşu esas olarak **pipeline'ın uçtan uca çalıştığını** doğrular "
        "(ST-graf kurulumu, GCN+GRU eğitimi, sızıntısız hedef, export).",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Karşılaştırma raporu: %s", path)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    export_for_colab()
    train_local()
