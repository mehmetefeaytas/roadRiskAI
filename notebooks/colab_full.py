# RoadRisk AI — STGNN TUM-AG A100 egitimi (v3 / U2).
# Colab'a yapistirilir; oncesinde: !pip -q install torch_geometric holidays catboost
# Girdi: segments_stgnn.parquet, matched_stgnn.parquet, weather.parquet (/content'e yukle).
# CIKTI: /content/stgnn_full_ckpt.pt — egitim biter bitmez AYNI HUCREDE indirilir
# (gecen kosuda VM kapaninca agirliklar kaybolmustu; bu kez indirme otomatik).
import time, numpy as np, pandas as pd, torch
from collections import defaultdict
from torch import nn
from torch_geometric.nn import GCNConv
from sklearn.metrics import average_precision_score
import holidays

t0 = time.time()
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
print('DEVICE:', dev, torch.cuda.get_device_name(0) if dev == 'cuda' else '')

DS, DE = pd.Timestamp('2021-01-01'), pd.Timestamp('2023-06-30')
DISTRICT = None  # TUM AG — bolge filtresi yok (v2'de 6725-seg kutuydu)
HIDDEN = 48
STATIC = ['length_m', 'maxspeed_kph', 'sinuosity', 'junction_degree', 'oneway']
WX = ['precipitation', 'rain', 'snowfall', 'temperature_2m', 'wind_speed_10m']

seg = pd.read_parquet('/content/segments_stgnn.parquet')
mc = pd.read_parquet('/content/matched_stgnn.parquet')
wx = pd.read_parquet('/content/weather.parquet')

if DISTRICT is not None:
    m = ((seg.seg_lat >= DISTRICT['south']) & (seg.seg_lat <= DISTRICT['north']) &
         (seg.seg_lon >= DISTRICT['west']) & (seg.seg_lon <= DISTRICT['east']))
    sub = seg[m].reset_index(drop=True)
else:
    sub = seg.reset_index(drop=True)
sid = sub.segment_id.tolist()
idx = {s: i for i, s in enumerate(sid)}
Nn = len(sid)

n2s = defaultdict(list)
for _, r in sub.iterrows():
    n2s[r.u].append(idx[r.segment_id]); n2s[r.v].append(idx[r.segment_id])
edges = set()
for lst in n2s.values():
    for a in lst:
        for b in lst:
            if a != b:
                edges.add((a, b))
ei = np.array(sorted(edges), dtype=np.int64).T if edges else np.zeros((2, 0), np.int64)
print('graf:', Nn, 'segment', ei.shape[1], 'kenar')

dates = pd.date_range(DS, DE, freq='D').date
Tn = len(dates); d2t = {d: i for i, d in enumerate(dates)}
wx = wx.copy(); wx['date'] = wx.time_utc.dt.tz_convert('America/Los_Angeles').dt.date
dwx = wx.groupby('date')[[c for c in WX if c in wx.columns]].mean()

st = sub[STATIC].astype(float).fillna(sub[STATIC].astype(float).median()).to_numpy(np.float32)
y = np.zeros((Tn, Nn), np.float32)
mm = mc[mc.segment_id.isin(idx)].copy()
mm_d = mm.crash_dt_utc.dt.tz_convert('America/Los_Angeles').dt.date
for s, d in zip(mm.segment_id, mm_d):
    if d in d2t:
        y[d2t[d], idx[s]] = 1.0
scrash = {}
for s, g in mm.groupby('segment_id'):
    arr = np.sort(np.array([d2t.get(d, -1) for d in g.crash_dt_utc.dt.tz_convert('America/Los_Angeles').dt.date]))
    scrash[idx[s]] = arr[arr >= 0]

feats = STATIC + WX + ['dow', 'is_weekend', 'is_holiday', 'hist_crash_30d']
Fn = len(feats)
X = np.zeros((Tn, Nn, Fn), np.float32)
hol = holidays.US(years=list(range(DS.year, DE.year + 1)))
ns, nw = len(STATIC), len(WX)
for ti, d in enumerate(dates):
    X[ti, :, :ns] = st
    if d in dwx.index:
        X[ti, :, ns:ns + nw] = dwx.loc[d, WX].to_numpy(np.float32)
    base = ns + nw
    dow = d.weekday()
    X[ti, :, base] = dow; X[ti, :, base + 1] = float(dow >= 5); X[ti, :, base + 2] = float(d in hol)
    for node, tarr in scrash.items():
        X[ti, node, base + 3] = int(np.sum((tarr < ti) & (tarr >= ti - 30)))
print('veri seti kuruldu %.1fs | X' % (time.time() - t0), X.shape, 'pozitif', int(y.sum()))

x = torch.tensor(X).to(dev); yt = torch.tensor(y).to(dev)
eit = torch.tensor(ei, dtype=torch.long).to(dev)
split = int(Tn * 0.8)
mean = x[:split].reshape(-1, Fn).mean(0); std = x[:split].reshape(-1, Fn).std(0).clamp_min(1e-6)
xn = (x - mean) / std

class STGNN(nn.Module):
    def __init__(s, inf, h=48):
        super().__init__(); s.g1 = GCNConv(inf, h); s.g2 = GCNConv(h, h)
        s.gru = nn.GRU(h, h, batch_first=True); s.head = nn.Linear(h, 1); s.act = nn.ReLU()
    def forward(s, x, ei):
        sp = [s.act(s.g2(s.act(s.g1(x[t], ei)), ei)) for t in range(x.shape[0])]
        o, _ = s.gru(torch.stack(sp, 1)); return s.head(o).squeeze(-1)

torch.manual_seed(42)
net = STGNN(Fn, HIDDEN).to(dev)
pw = ((yt[:split] == 0).sum() / (yt[:split].sum() + 1e-6)).detach()
lf = nn.BCEWithLogitsLoss(pos_weight=pw); opt = torch.optim.Adam(net.parameters(), lr=0.005, weight_decay=1e-4)
amp = torch.autocast(device_type='cuda', dtype=torch.bfloat16, enabled=(dev == 'cuda'))

# Parcali BPTT: tum-ag GRU tek sekansta 40GB'a sigmaz (45GB istiyor) ->
# 128 gunluk parcalar, gizli durum parcalar arasi detach ile tasinir.
CHUNK = 128

def chunk_logits(t0i, t1i, h):
    sp = [net.act(net.g2(net.act(net.g1(xn[t], eit)), eit)) for t in range(t0i, t1i)]
    o, h2 = net.gru(torch.stack(sp, 1), h)
    return net.head(o).squeeze(-1).T, h2  # (chunk, N), hidden

net.train(True)
EPOCHS = 150
for ep in range(EPOCHS):
    opt.zero_grad(); h = None; tot = 0.0
    for c0 in range(0, split, CHUNK):
        c1 = min(c0 + CHUNK, split)
        with amp:
            lt, h = chunk_logits(c0, c1, h)
            loss = lf(lt, yt[c0:c1]) * ((c1 - c0) / split)
        loss.backward(); h = h.detach(); tot += float(loss.item())
    opt.step()
    if (ep + 1) % 25 == 0:
        gb = torch.cuda.max_memory_allocated() / 1e9 if dev == 'cuda' else 0
        print('epoch %d/%d loss=%.4f (%.0fs, %.1f GB)' % (ep + 1, EPOCHS, tot, time.time() - t0, gb))
net.train(False)
with torch.no_grad(), amp:
    h = None; parts = []
    for c0 in range(0, Tn, CHUNK):
        c1 = min(c0 + CHUNK, Tn)
        lt, h = chunk_logits(c0, c1, h)
        parts.append(torch.sigmoid(lt.float()).cpu())
    pr = torch.cat(parts, 0).numpy()  # (T, N)
yn = y; yte = yn[split:].reshape(-1); pte = pr[split:].reshape(-1)
base = float(yte.mean()); stg = float(average_precision_score(yte, pte)) if yte.sum() else float('nan')

# --- ONCE KAYDET + INDIR (VM kopmasina karsi) — kiyas sonra ---
ckpt = dict(
    state_dict={k: v.cpu() for k, v in net.state_dict().items()},
    mean=mean.cpu(), std=std.cpu(), segment_ids=sid,
    feature_names=feats, dates=[str(d) for d in dates],
    hidden=HIDDEN, district=DISTRICT,
)
torch.save(ckpt, '/content/stgnn_full_ckpt.pt')
print('checkpoint kaydedildi (%.1f MB)' % (__import__('os').path.getsize('/content/stgnn_full_ckpt.pt') / 1e6))
try:
    from google.colab import files
    files.download('/content/stgnn_full_ckpt.pt')
    print('INDIRME TETIKLENDI — tarayici kaydetsin.')
except Exception as e:
    print('indirme tetiklenemedi:', e)

from catboost import CatBoostClassifier
xc = ((X - mean.cpu().numpy()) / std.cpu().numpy())
cb = CatBoostClassifier(iterations=400, depth=6, learning_rate=0.05, auto_class_weights='Balanced', verbose=False, task_type='GPU' if dev == 'cuda' else 'CPU')
cb.fit(xc[:split].reshape(-1, Fn), yn[:split].reshape(-1))
pc = cb.predict_proba(xc[split:].reshape(-1, Fn))[:, 1]
cat = float(average_precision_score(yte, pc)) if yte.sum() else float('nan')

print('\n=== SONUC (A100, TUM AG %d segment) ===' % Nn)
print('test pozitif segment-gun:', int(yte.sum()), '| taban oran: %.4e' % base)
print('STGNN    PR-AUC=%.4f  lift=%.1fx' % (stg, stg / base if base else 0))
print('CatBoost PR-AUC=%.4f  lift=%.1fx' % (cat, cat / base if base else 0))
print('toplam sure: %.0fs' % (time.time() - t0))
