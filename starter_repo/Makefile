PYTHON ?= python3

.PHONY: run test

run:
	PYTHONPATH=src $(PYTHON) -m fabric

test:
	PYTHONPATH=src $(PYTHON) -m pytest tests -q