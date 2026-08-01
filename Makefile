# FROZEN — complete on purpose. Nobody edits this file; if a target is wrong,
# raise it in the team channel (it's a shared-infra change, same bar as contracts.py).

.DEFAULT_GOAL := help
SHELL := /bin/bash

UV := $(shell command -v uv 2>/dev/null)
PY := .venv/bin/python
SPEC ?= 01_express_checkout
AUTO ?= 0

.PHONY: help setup load run ui mcp test preflight clean

help:
	@echo "Targets:"
	@echo "  make setup                              uv venv + sync + .env from example + preflight"
	@echo "  make load                                run the problem package's load.sh against our CH service"
	@echo "  make run SPEC=01_express_checkout [AUTO=1]   run the full pipeline for a spec"
	@echo "  make ui                                  streamlit run src/lal_imli/ui/app.py"
	@echo "  make mcp                                 run the analytics MCP server"
	@echo "  make test                                pytest"
	@echo "  make preflight                           verify CH/Langfuse/keys/paths before you build"

setup:
ifdef UV
	uv venv --python 3.12 .venv
	uv sync --extra dev
else
	@echo "uv not found — falling back to venv + pip (run 'brew install uv' for the real path)"
	python3.12 -m venv .venv || python3 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[dev]"
endif
	@if [ ! -f .env ]; then cp .env.example .env; echo "wrote .env from .env.example — fill in your keys"; fi
	@$(MAKE) preflight

load:
	@test -n "$$ATLYS_PACKAGE_DIR" || (echo "ATLYS_PACKAGE_DIR not set — check .env"; exit 1)
	@echo "Loading problem package data via $$ATLYS_PACKAGE_DIR/data/load.sh into your ClickHouse service..."
	@echo "(this scaffold does not run it for you automatically — inspect the script and env first)"
	@echo "  CH='clickhouse-client --host ... --secure' DB=raw $$ATLYS_PACKAGE_DIR/data/load.sh"

run:
ifeq ($(AUTO),1)
	$(RUN_PY) -m lal_imli.pipeline --spec $(SPEC) --auto-approve
else
	$(RUN_PY) -m lal_imli.pipeline --spec $(SPEC)
endif

ui:
	$(RUN_STREAMLIT) run src/lal_imli/ui/app.py

mcp:
	$(RUN_PY) -m lal_imli.analytics.mcp_server

test:
	$(RUN_PYTEST)

preflight:
	$(RUN_PY) -m lal_imli.config --preflight

clean:
	rm -rf out/*

# --- resolve interpreter: uv run if available, else the venv directly -------
ifdef UV
RUN_PY := uv run python
RUN_PYTEST := uv run pytest
RUN_STREAMLIT := uv run streamlit
else
RUN_PY := $(PY)
RUN_PYTEST := .venv/bin/pytest
RUN_STREAMLIT := .venv/bin/streamlit
endif
