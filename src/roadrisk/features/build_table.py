"""Faz 2: modelleme tablosu üretimi (feature engineering).

Satırlar `(segment_id, saat)` ile anahtarlanır. Pozitifler: en az bir kazanın
eşleştiği segment-saatler. Negatifler: kazasız segment-saatlerden örneklenir.

Negatif örnekleme tasarımı (dokümante, `cfg.neg_sampling`):
    * ``random`` (v2 varsayılanı): negatifler TÜM ağ segmentlerinden ve rastgele
      saatlerden çekilir (klasik case-control). Model segmentler-ARASI risk
      sıralamasını öğrenir — harita/hotspot/öncelik/backtest bunun üzerine
      kuruludur. (v0.2'deki eşlenmiş tasarımın tüm-şehir sıralamasında klasik
      hotspot'a kaybettiği backtest ile gösterildi; bkz. reports/backtest.md.)
    * ``segment_matched``: her negatif için rastgele bir pozitifin segment'i ve
      günün-saati alınır; "hangi segment" sinyali bilinçli nötrlenir. Yalnız
      koşullu ("bu segment ne zaman riskli?") analiz için uygundur.
    Oran her iki tasarımda `neg_pos_ratio`.

Sızıntı (leakage) güvenliği:
    Tarihsel kaza sayıları bir satırın zaman damgasından KESİNLİKLE ÖNCEKİ
    kazalarla hesaplanır (`crash_dt_utc < t`); gelecekteki veya aynı saatteki
    kaza asla dahil edilmez.

`visibility` DÜŞÜRÜLÜR: Open-Meteo arşivi (ERA5) bu değişkeni döndürmez
(%100 null); sahte değer üretilmez.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import holidays
import numpy as np
import pandas as pd
from astral import LocationInfo
from astral.sun import sun

from roadrisk.config import Config, get_config
from roadrisk.data import weather as weather_mod
from roadrisk.features import map_match

if TYPE_CHECKING:
    import geopandas as gpd

logger = logging.getLogger(__name__)

MODEL_TABLE_PARQUET = "model_table.parquet"
_LOCAL_TZ = "America/Los_Angeles"
# ERA5 arşivinde bulunmadığı için modelden çıkarılan değişkenler.
_DROP_WEATHER = {"visibility"}


# --------------------------------------------------------------------------- #
# Pozitif / negatif örnekleme
# --------------------------------------------------------------------------- #


def _positives(matched: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Eşleşen kazaları (segment_id, saat) pozitiflerine indirger.

    `ksi_weighted`: şiddet-ağırlıklı hedef — satırdaki kazaların
    `cfg.severity_weights` (fatal=10, injury=5, pdo=1) toplamı. Belediye
    önceliklendirmesi (KSI) bu hedefi kullanır; ikili hedef `crash_occurred`.
    """
    df = matched.copy()
    df["timestamp_utc"] = df["crash_dt_utc"].dt.floor("h")
    df["ksi_w"] = df["severity"].map(cfg.severity_weights).fillna(1.0)
    grp = df.groupby(["segment_id", "timestamp_utc"], as_index=False).agg(
        crash_count=("segment_id", "size"), ksi_weighted=("ksi_w", "sum")
    )
    grp["crash_occurred"] = 1
    return grp


def _sample_negatives(
    positives: pd.DataFrame,
    cfg: Config,
    rng: np.random.Generator,
    all_segment_ids: np.ndarray | None = None,
) -> pd.DataFrame:
    """Negatif (kazasız) segment-saat örnekleri üretir.

    İki tasarım (`cfg.neg_sampling`):
      * ``random``          — segment TÜM ağdan, zaman aralıktan rastgele.
        Segmentler-arası sıralamayı destekler (harita/öncelik/backtest);
        v2 varsayılanı. `all_segment_ids` zorunludur.
      * ``segment_matched`` — segment + günün-saati pozitif dağılımına eşlenir;
        "hangi segment" sinyalini bilinçli nötrler (yalnız koşullu analiz için).

    Aynı (segment_id, timestamp) bir pozitifle veya başka bir negatifle
    çakışırsa yeniden örneklenir.
    """
    n_neg = int(round(cfg.neg_pos_ratio * len(positives)))
    pos_keys = set(zip(positives["segment_id"], positives["timestamp_utc"], strict=True))

    random_mode = cfg.neg_sampling == "random"
    if random_mode and all_segment_ids is None:
        raise ValueError("neg_sampling='random' için all_segment_ids gerekli.")

    # Pozitiflerin segment + saat-of-day + yerel tarih aralığı.
    pos_segments = positives["segment_id"].to_numpy()
    pos_hours = positives["timestamp_utc"].dt.tz_convert("UTC").dt.hour.to_numpy()

    start = pd.Timestamp(cfg.date_start, tz="UTC")
    end = pd.Timestamp(cfg.date_end, tz="UTC") + pd.Timedelta(days=1)
    total_days = (end - start).days

    neg_keys: set[tuple[str, pd.Timestamp]] = set()
    attempts = 0
    max_attempts = n_neg * 50
    while len(neg_keys) < n_neg and attempts < max_attempts:
        attempts += 1
        if random_mode:
            seg = str(all_segment_ids[int(rng.integers(0, len(all_segment_ids)))])
            hour = int(rng.integers(0, 24))
        else:
            i = rng.integers(0, len(positives))
            seg = pos_segments[i]
            hour = int(pos_hours[i])
        day_offset = int(rng.integers(0, total_days))
        ts = start + pd.Timedelta(days=day_offset, hours=hour)
        key = (seg, ts)
        if key in pos_keys or key in neg_keys:
            continue
        neg_keys.add(key)

    if len(neg_keys) < n_neg:
        logger.warning(
            "Hedeflenen %d negatiften yalnızca %d örneklendi (uzay dolu).",
            n_neg, len(neg_keys),
        )

    seg_ids, timestamps = zip(*neg_keys, strict=True)
    neg = pd.DataFrame(
        {
            "segment_id": list(seg_ids),
            "timestamp_utc": pd.DatetimeIndex(timestamps),
            "crash_count": 0,
            "ksi_weighted": 0.0,
            "crash_occurred": 0,
        }
    )
    return neg


# --------------------------------------------------------------------------- #
# Öznitelik ekleme
# --------------------------------------------------------------------------- #


def _add_temporal(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Yerel saate göre zamansal öznitelikler ekler (hour, dow, dark, holiday)."""
    local = df["timestamp_utc"].dt.tz_convert(_LOCAL_TZ)
    df["hour"] = local.dt.hour
    df["day_of_week"] = local.dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)

    lat, lon = cfg.bbox.centroid
    loc = LocationInfo(latitude=lat, longitude=lon)
    tz = ZoneInfo(_LOCAL_TZ)
    # Güneş doğuş/batış saatlerini benzersiz tarih başına bir kez hesapla.
    dates = local.dt.date
    sun_map: dict[object, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for d in dates.unique():
        s = sun(loc.observer, date=d, tzinfo=tz)
        sun_map[d] = (pd.Timestamp(s["sunrise"]), pd.Timestamp(s["sunset"]))

    local_idx = pd.DatetimeIndex(local)
    sunrise = pd.DatetimeIndex([sun_map[d][0] for d in dates])
    sunset = pd.DatetimeIndex([sun_map[d][1] for d in dates])
    df["is_dark"] = ((local_idx < sunrise) | (local_idx > sunset)).astype(int)

    years = range(cfg.date_start.year, cfg.date_end.year + 1)
    us_holidays = holidays.US(years=list(years))
    # Tatil kontrolü satır başına değil TEKİL tarih başına (27k satırda ~100×).
    holiday_dates = {d for d in dates.unique() if d in us_holidays}
    df["is_holiday"] = dates.isin(holiday_dates).astype(int)

    # Döngüsel (cyclic) kodlama — saat/gün/ay'ın periyodik yapısı ağaçlara daha
    # anlamlı gelsin (23:00 ile 00:00 komşu olsun).
    hour = df["hour"].to_numpy()
    dow = df["day_of_week"].to_numpy()
    month = local.dt.month.to_numpy()
    df["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    df["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    df["dow_cos"] = np.cos(2 * np.pi * dow / 7)
    df["month_sin"] = np.sin(2 * np.pi * month / 12)
    df["month_cos"] = np.cos(2 * np.pi * month / 12)
    df["day_of_year"] = local.dt.dayofyear.to_numpy()
    return df


def _add_weather(
    df: pd.DataFrame, cfg: Config, wx: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Saatlik hava durumunu zaman damgasına göre ekler (visibility düşürülür).

    `wx` verilirse (ör. arşiv + 48s forecast birleşimi) o çerçeve kullanılır;
    verilmezse arşiv çekilir (eğitimdeki davranış — değişmedi).
    """
    wx = weather_mod.fetch_weather(cfg) if wx is None else wx
    wx = wx.drop(columns=[c for c in _DROP_WEATHER if c in wx.columns])
    # Tek nokta: zaman bazlı ortalama (grid ise noktalar arası ortalama).
    wx_vars = [c for c in wx.columns if c not in {"time_utc", "lat", "lon"}]
    wx_hourly = wx.groupby("time_utc", as_index=False)[wx_vars].mean()
    wx_hourly = wx_hourly.rename(columns={"time_utc": "timestamp_utc"})
    return df.merge(wx_hourly, on="timestamp_utc", how="left")


def _add_road(df: pd.DataFrame, segments: gpd.GeoDataFrame) -> pd.DataFrame:
    """Segment geometri/öznitelik alanlarını segment_id üzerinden ekler."""
    seg = segments.copy()
    # Centroid metrik CRS'de hesaplanır (geographic CRS uyarısını önler), sonra 4326.
    centroids = seg.geometry.to_crs(3857).centroid.to_crs(4326)
    road_cols = [
        "segment_id", "highway", "length_m", "lanes", "maxspeed_kph",
        "sinuosity", "junction_degree", "oneway",
    ]
    seg_feat = seg[road_cols].copy()
    seg_feat["seg_lat"] = centroids.y.to_numpy()
    seg_feat["seg_lon"] = centroids.x.to_numpy()
    return df.merge(seg_feat, on="segment_id", how="left")


_HIST_WINDOWS = (7, 30, 90, 365)  # gün


def _crash_arrays(matched: pd.DataFrame) -> dict[str, np.ndarray]:
    """Segment başına sıralı kaza zaman damgaları (int64 ns)."""
    return {
        seg: np.sort(grp["crash_dt_utc"].to_numpy())
        for seg, grp in matched.groupby("segment_id")
    }


def _hist_counts(
    seg_ids: np.ndarray,
    ts: np.ndarray,
    crash_arrays: dict[str, np.ndarray],
) -> dict[str, np.ndarray]:
    """Her (segment, t) için t'den KESİNLİKLE önce kaza sayıları.

    Döner: {'all': ..., 7: ..., 30: ..., 90: ..., 365: ...}. Kazası olmayan
    segmentler anında atlanır (crash_arrays yalnızca kazalı segmentleri içerir).
    """
    n = len(seg_ids)
    out = {"all": np.zeros(n, np.int64)}
    windows = {w: np.timedelta64(w, "D") for w in _HIST_WINDOWS}
    for w in _HIST_WINDOWS:
        out[w] = np.zeros(n, np.int64)
    for i in range(n):
        times = crash_arrays.get(seg_ids[i])
        if times is None:
            continue
        t = ts[i]
        before = np.searchsorted(times, t, side="left")
        out["all"][i] = before
        for w, wd in windows.items():
            out[w][i] = before - np.searchsorted(times, t - wd, side="left")
    return out


def _add_historical(df: pd.DataFrame, matched: pd.DataFrame) -> pd.DataFrame:
    """Sızıntı-güvenli çoklu-pencere tarihsel kaza sayıları (t'den önce)."""
    crash_arrays = _crash_arrays(matched)
    seg = df["segment_id"].to_numpy()
    ts = df["timestamp_utc"].to_numpy()
    counts = _hist_counts(seg, ts, crash_arrays)
    df["hist_crash_count"] = counts["all"]
    for w in _HIST_WINDOWS:
        df[f"hist_crash_{w}d"] = counts[w]
    return df


def _add_neighbor_history(
    df: pd.DataFrame,
    segments: gpd.GeoDataFrame,
    matched: pd.DataFrame,
    adj: tuple | None = None,
) -> pd.DataFrame:
    """Komşu segmentlerin sızıntı-güvenli son kaza sinyali (propagasyon).

    Her (segment, t) için, kavşak komşularının t'den önceki kaza sayıları
    toplanır (all-time + 30 gün). Bu, mekânsal risk yayılımını CatBoost'a taşır.

    İki yol (çıktıları BİREBİR aynı — test_features eşitlik testi):
      * TEK zaman damgası (serving `score_all`): seyrek matvec —
        `neigh = A @ hist_vektörü` (yalnız kazalı segmentler dolu). O(N) Python
        döngüsü yerine tek çarpım (~135 ms → ~10 ms).
      * Karışık zaman damgaları (eğitim tablosu): satır-genişletme yolu.

    `adj`: önceden hesaplanmış `(csr_matrix, idx)` (RiskService önbelleği);
    verilmezse gerektiğinde kurulur.
    """
    from roadrisk.features.adjacency import adjacency_csr, neighbor_map

    crash_arrays = _crash_arrays(matched)
    seg = df["segment_id"].to_numpy()
    ts = df["timestamp_utc"].to_numpy()

    uniq_ts = df["timestamp_utc"].unique()
    if len(uniq_ts) == 1 and len(df) > 100:
        # --- Hızlı yol: tek t → komşu toplamı = A @ hist (seyrek matvec). ---
        a_mat, idx = adj if adj is not None else adjacency_csr(segments)
        t0 = ts[0]
        crashed = [s for s in crash_arrays if s in idx]
        h_all = np.zeros(len(idx), np.float32)
        h_30 = np.zeros(len(idx), np.float32)
        if crashed:
            c = _hist_counts(
                np.array(crashed), np.full(len(crashed), t0), crash_arrays
            )
            pos = np.array([idx[s] for s in crashed])
            h_all[pos] = c["all"]
            h_30[pos] = c[30]
        na = a_mat @ h_all
        n30 = a_mat @ h_30
        row_pos = np.array([idx.get(s, -1) for s in seg])
        ok = row_pos >= 0
        neigh_all = np.zeros(len(df), np.int64)
        neigh_30d = np.zeros(len(df), np.int64)
        neigh_all[ok] = np.rint(na[row_pos[ok]]).astype(np.int64)
        neigh_30d[ok] = np.rint(n30[row_pos[ok]]).astype(np.int64)
        df["neigh_crash_count"] = neigh_all
        df["neigh_crash_30d"] = neigh_30d
        return df

    # --- Genel yol: satırları komşularına genişlet, tek seferde say, topla. ---
    nbrs = neighbor_map(segments)
    exp_seg: list[str] = []
    exp_ts: list[np.datetime64] = []
    exp_row: list[int] = []
    for i in range(len(df)):
        for nb in nbrs.get(seg[i], ()):
            if nb in crash_arrays:  # yalnızca kazalı komşular katkı verir
                exp_seg.append(nb)
                exp_ts.append(ts[i])
                exp_row.append(i)

    neigh_all = np.zeros(len(df), np.int64)
    neigh_30d = np.zeros(len(df), np.int64)
    if exp_row:
        c = _hist_counts(np.array(exp_seg), np.array(exp_ts), crash_arrays)
        rows = np.array(exp_row)
        np.add.at(neigh_all, rows, c["all"])
        np.add.at(neigh_30d, rows, c[30])
    df["neigh_crash_count"] = neigh_all
    df["neigh_crash_30d"] = neigh_30d
    return df


def _add_interactions(df: pd.DataFrame) -> pd.DataFrame:
    """Az sayıda anlamlı etkileşim (ıslak+hızlı, karanlık+yağış)."""
    precip = df.get("precipitation")
    if precip is not None:
        df["precip_x_dark"] = precip.fillna(0) * df["is_dark"]
        df["precip_x_speed"] = precip.fillna(0) * df["maxspeed_kph"].fillna(0)
    return df


def _add_context(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """POI (okul/gece hayatı/sinyal/lit) + exposure (PeMS hacim) öznitelikleri.

    Eğitim ve serving AYNI fonksiyonu kullanır (parite). Exposure parquet'i
    yoksa hacim kolonu HİÇ eklenmez (etiketli config-off; sahte değer yok).
    """
    from roadrisk.data.exposure import _add_exposure, load_exposure
    from roadrisk.features.poi import _add_poi, load_poi

    df = _add_poi(df, load_poi(cfg))
    return _add_exposure(df, load_exposure(cfg))


# --------------------------------------------------------------------------- #
# Ana akış
# --------------------------------------------------------------------------- #


def build_model_table(cfg: Config | None = None) -> pd.DataFrame:
    """Uçtan uca modelleme tablosunu üretir ve processed'e kaydeder."""
    cfg = cfg or get_config()
    rng = np.random.default_rng(cfg.random_seed)

    segments = map_match.build_segments(cfg)
    matched = map_match.match_crashes(cfg)

    positives = _positives(matched, cfg)
    negatives = _sample_negatives(
        positives, cfg, rng, all_segment_ids=segments["segment_id"].to_numpy()
    )
    logger.info(
        "Pozitif: %d, Negatif: %d (oran ~%.1f)",
        len(positives), len(negatives), len(negatives) / max(len(positives), 1),
    )

    table = pd.concat([positives, negatives], ignore_index=True)
    table = _add_temporal(table, cfg)
    table = _add_weather(table, cfg)
    table = _add_road(table, segments)
    table = _add_historical(table, matched)
    table = _add_neighbor_history(table, segments, matched)
    table = _add_interactions(table)
    table = _add_context(table, cfg)

    # Karıştır (deterministik).
    table = table.sample(frac=1.0, random_state=cfg.random_seed).reset_index(drop=True)

    path = cfg.paths.resolved("processed") / MODEL_TABLE_PARQUET
    table.to_parquet(path)

    pos_rate = table["crash_occurred"].mean()
    logger.info("Modelleme tablosu yazıldı: %s (%d satır)", path, len(table))
    logger.info("Pozitif oranı (class balance): %.3f", pos_rate)
    logger.info("Kolonlar: %s", list(table.columns))
    return table


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    tbl = build_model_table()
    with pd.option_context("display.max_columns", None, "display.width", 160):
        logger.info("Örnek satırlar:\n%s", tbl.head(3).to_string())
        logger.info("Null oranları:\n%s", tbl.isna().mean().round(3).to_string())
