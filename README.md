# F1 Paywall Study: Data Pipeline

In 2026, F1's US broadcast rights moved from ESPN/ABC to an exclusive Apple TV subscription. This repo
builds the data to estimate how US fan attention changed relative to countries whose broadcaster did not
change. The outcome proxy is daily Wikipedia pageviews by country and article (Wikimedia
differential-privacy dataset). It builds data only: no modeling.

UCLA Anderson MGMTMSA-431. Source of truth: [SPEC.md](SPEC.md). Where the real data differed from the
spec, the differences and decisions are in [docs/data_quality_log.md](docs/data_quality_log.md).

## Load the data

The built panels are in the repo, so no rebuild is needed. Run from the repo root:

```python
import pandas as pd

panel = pd.read_parquet("data/processed/panel_race_weekend.parquet")  # race x country x group x window
daily = pd.read_parquet("data/processed/panel_daily.parquet")         # date x country x group

# Example: gap-free race weekends, all F1 pages, US and core donors
df = panel[
    (panel.window == "weekend")
    & (panel.article_group == "f1_total")
    & ~panel.has_gap
    & (panel.is_treated | panel.is_donor_core)
]
```

Every column is described in [docs/data_dictionary.md](docs/data_dictionary.md). Read its first section
before modeling. In short:

- `has_gap` marks affected windows. All US data before 2023-09-20 is flagged.
- 0 views means nothing was above the release threshold; null means no data.
- The `baseline` window usually contains another race weekend (78 of 93 races).
- `country_code` `NA` is Namibia.

## Rebuild the data

Needs Python 3.11 or later, `make` and an internet connection. No API keys.

```bash
make all
```

This creates `.venv` if needed, then runs `articles`, `races`, `controls`, `pageviews`, `panel` and `qa`.
Days already marked `ok` in `data/processed/pull_manifest.csv` are not downloaded again, so on a clone
with the committed data it takes minutes. API responses are cached in `data/cache/`. The race-data API
(Jolpica) allows only a few hundred calls an hour: if you see `rate limited` messages, let it wait.
Interrupting is safe, because finished calls stay cached.

To download every day again (about 30 GB uncompressed; about 10 minutes on 2026-11-29):

```bash
make pageviews FORCE=1
```

| command | does |
|---|---|
| `make help` | lists all targets |
| `make articles` | article universe → `data/reference/articles.csv` |
| `make races` / `make controls` | race calendar / competitiveness |
| `make pageviews DATES=2025-05-04,2026-05-03` | specific days (or `START=… END=…`) |
| `make regression` | the six reference values of SPEC §7.5 |
| `make panel` | both panels and donor eligibility |
| `make qa` | [reports/qa/qa_report.md](reports/qa/qa_report.md); exits non-zero on a FAIL |

## Data freeze (2026-12-08)

1. Fill in the manual files (below).
2. Run `make all REFRESH=1`. `REFRESH=1` re-reads the APIs; the pageview step fetches the days not yet
   `ok` (from 2026-11-29 on, plus the empty 2026-11-08).
3. If `git diff data/reference/articles.csv` shows **new pages**, run `make pageviews FORCE=1`, then
   `make panel qa`: rows for a new page may not have been kept the first time.
4. Review [the QA report](reports/qa/qa_report.md) and [unresolved titles](reports/qa/unresolved_titles.csv)
   (check whether `2026_Abu_Dhabi_Grand_Prix` now exists), update the data quality log, and commit.

## Manual files

People fill these in under `data/reference/`; examples are in
[docs/manual_file_examples.md](docs/manual_file_examples.md). Every row needs a `source_url`.

| file | after editing, run |
|---|---|
| `articles_manual.csv` | `make articles`, then step 3 above if pages were added |
| `race_exceptions_manual.csv` | `make races panel qa` |
| `treatment_manual.csv` | `make panel` |
| `viewership_us_manual.csv` | `make qa` (produces the go/no-go proxy validation) |

Analysis choices (article groups, windows, donor rule) are in [config.yaml](config.yaml); after changing
them, run `make panel qa`.
