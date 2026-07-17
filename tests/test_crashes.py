"""Faz 1: kaza modülü saf (ağsız) fonksiyon testleri."""

from __future__ import annotations

import pandas as pd

from roadrisk.data import crashes


def test_crashes_csv_urls_format() -> None:
    urls = crashes.CRASHES_CSV_URLS
    assert 2021 in urls and 2022 in urls and 2023 in urls
    url = urls[2023]
    assert url.startswith("https://data.ca.gov/dataset/")
    assert url.endswith("/download/crashes_2023.csv")
    assert "/resource/" in url


def test_derive_severity_precedence() -> None:
    injured = pd.Series([0, 3, 0, 2])
    killed = pd.Series([0, 0, 1, 1])
    sev = crashes._derive_severity(injured, killed)
    # 0/0 → pdo, injured>0 → injury, killed>0 → fatal (killed öncelikli)
    assert list(sev) == ["pdo", "injury", "fatal", "fatal"]
