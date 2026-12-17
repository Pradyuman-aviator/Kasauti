# Windows without make: run the python commands shown on each line directly.
PY ?= python

.PHONY: install test lint demo bench

install:
	$(PY) -m pip install -e ".[dev]"

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check kasauti demo tests

demo:            # make demo SCENARIO=N1
	$(PY) -m kasauti.cli demo $(or $(SCENARIO),N1)

bench:
	$(PY) -m bench.harness 70 --all-seeds
