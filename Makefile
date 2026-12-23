VENV        := .venv
PYTHON      := $(VENV)/bin/python
PIP         := $(VENV)/bin/pip
MAP         ?= maps/valid/linear.txt
ARGS        ?=

.DEFAULT_GOAL := install
.PHONY: install run capacity bench showcase debug lint lint-strict test clean

install:
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

run:
	$(PYTHON) -m fly_in.main $(MAP) $(ARGS)

capacity:
	$(PYTHON) -m fly_in.main $(MAP) --capacity-info $(ARGS)

bench:
	$(PYTHON) -m fly_in.benchmarks

showcase:
	$(PYTHON) -m showcase.export

debug:
	$(PYTHON) -m pdb -m fly_in.main $(MAP)

lint:
	$(PYTHON) -m flake8 .
	$(PYTHON) -m mypy . --warn-return-any --warn-unused-ignores \
		--ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

lint-strict:
	$(PYTHON) -m flake8 .
	$(PYTHON) -m mypy . --strict

test:
	$(PYTHON) -m pytest -q --ignore=entrega/

clean:
	rm -rf .mypy_cache .pytest_cache *.egg-info
	find . -path ./$(VENV) -prune -o -type d -name "__pycache__" -exec rm -rf {} +
