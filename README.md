# F1 Paywall Study: Data Pipeline

In 2026, F1's US broadcast rights moved from ESPN/ABC to an exclusive Apple TV subscription. This repo
builds the data to estimate how US fan attention changed relative to countries whose broadcaster did not
change. The outcome proxy is daily Wikipedia pageviews by country and article (Wikimedia
differential-privacy dataset). It builds data only: no modeling.

UCLA Anderson MGMTMSA-431. Source of truth: [SPEC.md](SPEC.md). Where the real data differed from the
spec, the differences and decisions are in [docs/data_quality_log.md](docs/data_quality_log.md).

## For modelers: read this first

Details for every column are in [docs/data_dictionary.md](docs/data_dictionary.md); the data decisions behind them
are in [docs/DECISIONS.md](docs/DECISIONS.md).

- **Filter** `has_gap == False` and `in_model_window == True` before any analysis.
- **0 views means "below the release threshold"**, not "no readers". Null means no data. Aggregate before modeling.
- **India is reverse-treated (D6).** Its broadcast got cheaper in 2024 (F1 TV Pro to FanCode). Use IN only from
  2024-01-01, never as a donor for a window that spans 2023 and 2024; a 2023 vs 2024 event study is the mirror of the US.
- **`us_access_tier`** (US live access per race): `free_broadcast_abc` (ABC, 2023-25), `cable_espn` (2023-25),
  `free_main_feed` (2026: Austria, Las Vegas), `free_altcast_only` (2026: Miami, Austin; Tubi altcast free, main feed
  paid), `paid_simulcast` (2026: Canada, Netflix), `paywalled` (the other 18 races of 2026).
- **Nielsen changed its method in 2025 (D2).** Five late-2025 audiences are "Big Data + Panel"
  (`is_big_data_panel`); show viewership results with and without them or add a dummy.
- **Join keys:** pageviews join to articles on `page_id` only (never `item_id` or title); panels join to races on
  `race_id`; treatment joins on `country_code` x `season`.

```python
import pandas as pd
panel = pd.read_parquet("data/processed/panel_race_weekend.parquet")  # race x country x group x window
daily = pd.read_parquet("data/processed/panel_daily.parquet")         # date x country x group
ok = panel[~panel.has_gap & panel.in_model_window & (panel.window == "weekend") & (panel.article_group == "f1_total")]
print(ok[ok.is_treated].groupby(["season", "us_access_tier"]).size())  # US race weekends per tier
print(daily[(daily.country_code == "US") & ~daily.has_gap].head())
```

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
- The `baseline` window is Tue-Thu of race week (days -5 to -3) and contains no other race weekend.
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
| `make manual` | import `data/reference/f1_manual_files.xlsx` into the three manual CSVs (run by `make panel`) |
| `make races` / `make controls` | race calendar / competitiveness |
| `make pageviews DATES=2025-05-04,2026-05-03` | specific days (or `START=… END=…`) |
| `make regression` | the six reference values of SPEC §7.5 |
| `make panel` | both panels and donor eligibility |
| `make qa` | [reports/qa/qa_report.md](reports/qa/qa_report.md); exits non-zero on a FAIL |

## Data freeze (2026-12-08)

1. Update the workbook if needed (below).
2. Run `make all REFRESH=1`. `REFRESH=1` re-reads the APIs; the pageview step fetches the days not yet
   `ok` (from 2026-11-29 on, plus the empty 2026-11-08).
3. If `git diff data/reference/articles.csv` shows **new pages**, run `make pageviews FORCE=1`, then
   `make panel qa`: rows for a new page may not have been kept the first time.
4. Review [the QA report](reports/qa/qa_report.md) and [unresolved titles](reports/qa/unresolved_titles.csv)
   (check whether `2026_Abu_Dhabi_Grand_Prix` now exists), update the data quality log, and commit.

## Manual files

The workbook `data/reference/f1_manual_files.xlsx` is the source of truth (D9); `make manual` writes the CSVs
under `data/reference/`. **Do not edit the CSVs by hand.** Every row needs a `source_url`
([examples](docs/manual_file_examples.md)).

| file | after editing, run |
|---|---|
| `articles_manual.csv` (edit by hand) | `make articles`, then step 3 above if pages were added |
| workbook: race exceptions | `make races panel qa` |
| workbook: treatment | `make panel` |
| workbook: viewership | `make qa` (proxy validation) |

Analysis choices (article groups, windows, donor rule) are in [config.yaml](config.yaml); after changing
them, run `make panel qa`.
