PY ?= python3
export PYTHONPATH := src:tests

.PHONY: help test test-unittest test-pytest lint dryrun demo build clean

help:
	@echo "make test        run the suite the way CI does (unittest + pytest)"
	@echo "make lint        ruff, if installed"
	@echo "make dryrun      show the exact request body for a few commands (no key needed)"
	@echo "make build       build sdist + wheel into dist/"
	@echo "make clean       remove caches and build output"

test: test-unittest test-pytest

test-unittest:
	$(PY) -m unittest discover -s tests -t tests -v

test-pytest:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check . || echo "ruff not installed: pip install -e .[dev]"

dryrun:
	@echo "--- ask (web search on) ---"
	$(PY) -m grok_builders_kit ask "What shipped in the latest Grok release?" --web --dry-run
	@echo "--- code review ---"
	@echo "def add(a, b=[]): b.append(a); return b" | $(PY) -m grok_builders_kit review - --dry-run

demo:
	$(PY) -m grok_builders_kit presets
	$(PY) -m grok_builders_kit doctor

build:
	$(PY) -m build

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
