.PHONY: help venv install dev-install ingest reindex run test lint clean

PYTHON ?= python3.8
VENV := .venv

help:
	@echo "Targets:"
	@echo "  venv         Create .venv with Python 3.8"
	@echo "  install      Install base requirements into .venv"
	@echo "  dev-install  Install + editable project"
	@echo "  ingest       Ingest the knowledge base into Chroma"
	@echo "  reindex      Clear and re-ingest"
	@echo "  run          Run the full agent (voice + API)"
	@echo "  test         Run pytest suite"
	@echo "  clean        Remove .venv, caches, and Chroma data"

venv:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip wheel setuptools

install: venv
	$(VENV)/bin/pip install -r requirements.txt

dev-install: install
	$(VENV)/bin/pip install -e .

ingest:
	PYTHONPATH=src $(VENV)/bin/python -m ascl.rag.ingest

reindex:
	PYTHONPATH=src $(VENV)/bin/python -m ascl.rag.ingest --clear

run:
	PYTHONPATH=src $(VENV)/bin/python -m ascl.main

test:
	PYTHONPATH=src $(VENV)/bin/pytest -q

clean:
	rm -rf $(VENV) .pytest_cache __pycache__ src/**/__pycache__ \
		data/chroma data/audio_cache logs/*.log
