# F1 Paywall Study: data pipeline (see SPEC.md)
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

# make pageviews DATES=2025-05-04,2026-05-03   specific days
# make pageviews START=2025-05-01 END=2025-05-07   a range (default: config range)
# FORCE=1 re-downloads days already marked ok
PV_ARGS = $(if $(DATES),--dates $(DATES)) $(if $(START),--start $(START)) $(if $(END),--end $(END)) $(if $(FORCE),--force)
# REFRESH=1 ignores cached API responses (use at the data freeze)
API_ARGS = $(if $(REFRESH),--refresh)

.PHONY: help setup articles races controls pageviews regression manual home_drivers panel modeling_inputs qa proxy2 all

help:  ## List the targets
	@grep -E '^[a-z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  make %-10s %s\n", $$1, $$2}'

setup:  ## Create .venv and install requirements.txt
	python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Python >= 3.11 required")'
	python3 -m venv .venv
	.venv/bin/python -m pip install -q -r requirements.txt

articles:  ## Build data/reference/articles.csv
	$(PYTHON) src/build_articles.py $(API_ARGS)

races:  ## Build data/reference/races.csv
	$(PYTHON) src/build_races.py $(API_ARGS)

controls:  ## Build data/reference/race_controls.csv
	$(PYTHON) src/build_race_controls.py $(API_ARGS)

pageviews:  ## Download and filter pageviews (full run: ~27 GB; DATES=... for specific days)
	$(PYTHON) src/pull_pageviews.py $(PV_ARGS)

regression:  ## Check the six reference values of SPEC 7.5
	$(PYTHON) src/qa.py --regression

manual:  ## Import data/reference/f1_manual_files.xlsx into the three manual CSVs
	$(PYTHON) src/import_manual.py

home_drivers:  ## Build data/reference/home_drivers.csv (Jolpica starters by nationality)
	$(PYTHON) src/build_home_drivers.py $(API_ARGS)

panel: manual home_drivers  ## Build the daily and race-weekend panels
	$(PYTHON) src/build_panel.py

modeling_inputs: panel  ## Build panel_race_outcomes.parquet and race_pairs_us.csv for the modeling team
	$(PYTHON) src/build_modeling_inputs.py

qa:  ## Write reports/qa/qa_report.md and plots
	$(PYTHON) src/qa.py

proxy2:  ## Proxy validation v2 and the 2026 decline diagnostic (reports/qa/proxy_v2*)
	$(PYTHON) src/proxy_v2.py

all:  ## Rebuild everything: (setup if needed,) articles, races, controls, pageviews, panel, qa
	test -x .venv/bin/python || $(MAKE) setup
	$(MAKE) articles
	$(MAKE) races
	$(MAKE) controls
	$(MAKE) pageviews
	$(MAKE) panel
	$(MAKE) qa
