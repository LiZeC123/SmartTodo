SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
CACHE_ENV := source $(ROOT)/scripts/env.sh
VENV := $(ROOT)/backend/venv
PYTHON := $(VENV)/bin/python
PYTEST_ARGS ?=

.PHONY: help env-check setup setup-backend setup-web dev web test test-web coverage lint type-check build verify clean clean-cache

help:
	@printf '%s\n' \
		'make env-check      Show the project-local cache and runtime variables' \
		'make setup          Install Python and frontend dependencies' \
		'make dev            Run the Flask development server on localhost:4231' \
		'make web            Run the Vite development server' \
		'make test           Run backend tests with an isolated runtime directory' \
		'make test-web       Run browser-independent frontend model tests' \
		'make coverage       Run backend tests and write a coverage report to backend/htmlcov' \
		'make lint           Run Ruff on the backend application and tests' \
		'make type-check  Run Pyright on the backend application and frontend TypeScript checks' \
		'make build          Build the frontend' \
		'make verify         Run env-check, test, lint, both type checks and build' \
		'make clean          Remove generated build and coverage files' \
		'make clean-cache    Remove only the project .cache directory'

env-check:
	@$(CACHE_ENV) && \
		printf 'SMARTTODO_CACHE_DIR=%s\n' "$$SMARTTODO_CACHE_DIR" && \
		printf 'PIP_CACHE_DIR=%s\n' "$$PIP_CACHE_DIR" && \
		printf 'PYTHONPYCACHEPREFIX=%s\n' "$$PYTHONPYCACHEPREFIX" && \
		printf 'npm_config_cache=%s\n' "$$npm_config_cache" && \
		printf 'XDG_CACHE_HOME=%s\n' "$$XDG_CACHE_HOME" && \
		printf 'TMPDIR=%s\n' "$$TMPDIR" && \
		for path in "$$PIP_CACHE_DIR" "$$PYTHONPYCACHEPREFIX" "$$npm_config_cache" "$$XDG_CACHE_HOME" "$$TMPDIR"; do \
			case "$$path" in \
				"$$SMARTTODO_CACHE_DIR"/*) ;; \
				*) printf 'cache path is outside the project cache: %s\n' "$$path" >&2; exit 1 ;; \
			esac; \
		done && \
		printf 'SMARTTODO_BASE_DIR=%s\n' "$${SMARTTODO_BASE_DIR:-$(ROOT) (default)}"

$(PYTHON):
	@$(CACHE_ENV) && python3 -m venv "$(VENV)"

setup-backend: $(PYTHON)
	@$(CACHE_ENV) && "$(PYTHON)" -m pip install -r "$(ROOT)/backend/requirements.txt" -r "$(ROOT)/backend/requirements-dev.txt"

setup-web:
	@$(CACHE_ENV) && cd "$(ROOT)/web" && npm ci

setup: setup-backend setup-web

dev:
	@$(CACHE_ENV) && cd "$(ROOT)/backend" && PYTHONPATH=. "$(PYTHON)" run.py

web:
	@$(CACHE_ENV) && cd "$(ROOT)/web" && npm run dev

test:
	@$(CACHE_ENV) && \
		TEST_BASE="$$(mktemp -d "$$SMARTTODO_CACHE_DIR/smarttodo-test.XXXXXX")" && \
		trap 'rm -rf "$$TEST_BASE"' EXIT && \
		cd "$(ROOT)/backend" && \
		SMARTTODO_BASE_DIR="$$TEST_BASE" ENV=test PYTHONPATH=. "$(PYTHON)" -m pytest $(PYTEST_ARGS)

test-web:
	@$(CACHE_ENV) && cd "$(ROOT)/web" && npm test

coverage:
	@rm -rf "$(ROOT)/backend/htmlcov"
	@$(MAKE) --no-print-directory -C "$(ROOT)" test PYTEST_ARGS="--cov=app --cov-report=term-missing --cov-report=html"

lint:
	@$(CACHE_ENV) && cd "$(ROOT)/backend" && "$(PYTHON)" -m ruff check app

type-check:
	@$(CACHE_ENV) && cd "$(ROOT)/backend" && "$(VENV)/bin/pyright" --pythonpath "$(PYTHON)" app
	@$(CACHE_ENV) && cd "$(ROOT)/web" && npm run type-check

build:
	@$(CACHE_ENV) && cd "$(ROOT)/web" && npm run build

verify: env-check test test-web lint type-check build

clean:
	rm -rf "$(ROOT)/web/dist" "$(ROOT)/backend/htmlcov" "$(ROOT)/backend/.coverage" "$(ROOT)/backend/.pytest_cache" "$(ROOT)/backend/.ruff_cache"
	find "$(ROOT)/backend/app" -type d -name __pycache__ -prune -exec rm -rf -- {} +

clean-cache:
	rm -rf -- "$(ROOT)/.cache"
