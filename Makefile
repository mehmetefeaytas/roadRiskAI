# RoadRisk AI — Makefile
# uv tabanlı. Tüm komutlar .venv (Python 3.11) içinde çalışır.

.DEFAULT_GOAL := help
PY := uv run python

.PHONY: help setup lint format test data update features train serve web clean

help:  ## Komut listesini göster
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup:  ## Python 3.11 sanal ortam oluştur ve bağımlılıkları kur
	uv venv --python 3.11
	uv pip install -r requirements.txt
	uv pip install -e . --no-deps
	@echo "Kurulum tamam. 'make lint' ve 'make test' ile doğrulayın."

lint:  ## ruff ile lint + format kontrolü
	uv run ruff check .
	uv run ruff format --check .

format:  ## ruff ile otomatik format
	uv run ruff format .
	uv run ruff check --fix .

test:  ## pytest çalıştır
	uv run pytest

data:  ## Faz 1: kaza + yol + hava + suç (SFPD) verisini indir
	$(PY) -m roadrisk.data.ingest
	$(PY) -m roadrisk.data.crime
	$(PY) -m roadrisk.features.crime_index

update:  ## Canlı veri güncelleme (suç/hava artımlı + CCRS kontrol)
	$(PY) -m roadrisk.data.update

features:  ## Faz 2: map-matching + modelleme tablosu
	$(PY) -m roadrisk.features.build_table

train:  ## Faz 3: CatBoost baseline eğit
	$(PY) -m roadrisk.models.baseline

train-ksi:  ## KSI (şiddet-ağırlıklı) öncelik modelini eğit
	$(PY) -m roadrisk.models.ksi

backtest:  ## Rolling-origin backtest: model vs klasik hotspot
	$(PY) -m roadrisk.models.backtest

report:  ## Haftalık belediye brifingi üret (HTML)
	$(PY) -m roadrisk.product.report

serve:  ## Faz 6: FastAPI sunucusu
	uv run uvicorn roadrisk.api.main:app --reload --host 127.0.0.1 --port 8000

web:  ## Faz 8: statik frontend sun (http://127.0.0.1:5500)
	$(PY) -m http.server 5500 --directory web

clean:  ## Türetilmiş çıktıları temizle (ham veri hariç)
	rm -rf data/interim/* data/processed/* mlruns .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
