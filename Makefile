.DEFAULT_GOAL := help

CSV ?=
FREQ ?= 1h
# capital for the signal's projection block, e.g. make run CAPITAL=250000
export CAPITAL

help:  ## show available targets
	@grep -E '^[a-zA-Z_-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-12s %s\n", $$1, $$2}'

setup:  ## install dependencies and create .env from template if missing
	uv sync
	@test -f .env || (cp .env.example .env && echo ">> created .env — edit it and add your API key")

test:  ## run the unit tests (no LLM calls)
	uv run pytest

run:  ## run the crew (mode from .env, default hierarchical); optional CSV=path/to.csv
	./run.sh "" $(CSV)

run-hier:  ## run in hierarchical mode; optional CSV=path/to.csv
	./run.sh hierarchical $(CSV)

run-seq:  ## run in sequential fallback mode; optional CSV=path/to.csv
	./run.sh sequential $(CSV)

data:  ## regenerate the bundled synthetic sample CSV
	uv run python scripts/generate_sample_data.py

merge:  ## merge two OHLCV CSVs into pair format: make merge X=a.csv Y=b.csv OUT=out.csv [FREQ=1h]
	@test -n "$(X)" -a -n "$(Y)" -a -n "$(OUT)" || (echo "usage: make merge X=a.csv Y=b.csv OUT=out.csv [FREQ=1h]" && exit 1)
	uv run python scripts/merge_pair.py $(X) $(Y) $(OUT) --freq $(FREQ)

report:  ## render output/signal.json to output/signal_report.pdf
	uv run --with fpdf2 python scripts/signal_report.py

clean:  ## remove generated outputs
	rm -f output/signal*.json output/run_log*.md output/*.pdf

.PHONY: help setup test run run-hier run-seq data merge report clean
