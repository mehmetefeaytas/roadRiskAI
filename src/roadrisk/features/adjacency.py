"""Segment komşuluğu (bir kavşak düğümünü paylaşan edge'ler).

Hem CatBoost komşu-propagasyon feature'ı (`build_table`) hem de STGNN
(`stgnn`) için ortak. Seyrek (CSR) matris ve komşu-listesi biçimlerinde sunar.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import geopandas as gpd
    import pandas as pd
    from scipy.sparse import csr_matrix


def neighbor_map(segments: gpd.GeoDataFrame | pd.DataFrame) -> dict[str, list[str]]:
    """Her segment için komşu segment_id listesi (u veya v düğümünü paylaşanlar).

    Segment tablosunda `segment_id`, `u`, `v` kolonları bulunmalıdır.
    """
    node_to_segs: dict[int, list[str]] = defaultdict(list)
    for sid, u, v in zip(
        segments["segment_id"], segments["u"], segments["v"], strict=True
    ):
        node_to_segs[u].append(sid)
        node_to_segs[v].append(sid)

    nbrs: dict[str, set[str]] = defaultdict(set)
    for seg_list in node_to_segs.values():
        for a in seg_list:
            for b in seg_list:
                if a != b:
                    nbrs[a].add(b)
    return {sid: sorted(s) for sid, s in nbrs.items()}


def adjacency_csr(
    segments: gpd.GeoDataFrame | pd.DataFrame,
) -> tuple[csr_matrix, dict[str, int]]:
    """Simetrik komşuluk matrisi (CSR) ve segment_id→satır indeksi eşlemesi.

    A[i, j] = 1 ⇔ i ve j bir kavşak düğümü paylaşır (i ≠ j). Vektörize komşu
    agregasyonu (A @ vektör) için kullanılır.
    """
    import numpy as np
    from scipy.sparse import csr_matrix

    ids = list(segments["segment_id"])
    idx = {sid: i for i, sid in enumerate(ids)}
    nbrs = neighbor_map(segments)
    rows: list[int] = []
    cols: list[int] = []
    for sid, neigh in nbrs.items():
        i = idx[sid]
        for nb in neigh:
            rows.append(i)
            cols.append(idx[nb])
    data = np.ones(len(rows), dtype=np.float32)
    n = len(ids)
    return csr_matrix((data, (rows, cols)), shape=(n, n)), idx
