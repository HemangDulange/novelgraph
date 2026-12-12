PY ?= python3
PIP ?= $(PY) -m pip
BOOKS := dracula pride-and-prejudice sherlock-holmes great-expectations little-women
HAS_WEB := $(wildcard web/package.json)

.PHONY: install test lint pipeline web dev format screenshots

install:
	$(PIP) install -e ".[dev]"
	-$(PIP) install -e ".[coref]"
	$(PY) -m spacy download en_core_web_sm
ifneq ($(HAS_WEB),)
	cd web && npm ci
endif

test:
	$(PY) -m pytest
ifneq ($(HAS_WEB),)
	cd web && npm test
endif

lint:
	ruff check .
	ruff format --check .
ifneq ($(HAS_WEB),)
	cd web && npm run lint
endif

format:
	ruff format .
	ruff check --fix .

pipeline:
	$(PY) -m novelgraph.cli ingest all
	$(PY) -m novelgraph.cli characters all --top 0
	$(PY) bench/eval_characters.py
	$(PY) -m novelgraph.cli interactions all
	$(PY) bench/eval_dialogue.py
	$(PY) bench/runtime.py
	$(PY) -m novelgraph.cli export all
	$(PY) bench/report.py

web:
	cd web && npm run build

dev:
	cd web && npm run dev

screenshots: web
	$(PY) scripts/capture.py
