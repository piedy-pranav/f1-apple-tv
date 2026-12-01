# SPEC — F1 Paywall Study: Data Pipeline

**Owner:** Pranav (data lead) · **Consumers:** Forum, Yash (modeling)
**Course:** UCLA Anderson MGMTMSA-431 Internet Customer Analytics · **Project due:** Dec 15, 2026
**Data freeze:** Dec 8, 2026 (after the Abu Dhabi GP file for 2026-12-06 is published)

> **Instructions for Claude Code:** This file is the source of truth. Build the pipeline in the order of §10. Test every step on a small sample before running it in full. **Ask before starting the full pageview download (§6.3).** Never invent values in the manual files (§8). If an API response differs from what this spec says, stop and report the difference; don't silently work around it. Commit after each completed step.


> **As built (read this first).** The pipeline was built from this spec and then changed where real data
> differed. Where this file and these notes disagree, the notes win; the full list is in
> [`docs/data_quality_log.md`](docs/data_quality_log.md) and the later data decisions D1-D9 are in
> [`docs/DECISIONS.md`](docs/DECISIONS.md), which overrides this file wherever they conflict.
> - **Join key:** `page_id` only (§6.1, §7.3). `item_id` is wrong on 344 source rows in 2026-07-17..09-30.
> - **Gap flags:** the panels carry `has_gap`. It covers days not `ok` in the manifest, partial days
>   (`data_quality.partial_days`), older-method days (threshold 450, `data_quality.low_coverage_days`) and all
>   US rows from 2023-02-06 to 2023-09-19. Pageview parquet rows carry `low_coverage`.
> - **Section redirects** (e.g. `F1_TV`) are rejected as unresolved unless allowed in
>   `config.articles.allowed_section_redirects` (`MotoGP`).
> - **Manual files** come from `data/reference/f1_manual_files.xlsx` via `make manual` (D9); do not edit the CSVs.
> - **Extra columns:** `us_access_tier`, `is_reverse_treated`, `in_model_window` (D2, D4, D6); `is_us_specific`
>   also covers Haas and US circuit pages; `baseline_window_days` is now `[-5, -3]`.
> - **Donors:** India is excluded from the donor flags because it is reverse-treated (D6).
> - **Extra make targets:** `manual`, `regression`; `panel` depends on `manual`.

---

## 1. Research context (why this data exists)

In 2026 F1's US broadcast rights moved from ESPN/ABC (cable plus some free-to-air) to an **exclusive Apple TV subscription**. We estimate how much **US fan attention** changed relative to other countries whose broadcasters did not change, and whether the change differs between **casual-fan** and **core-fan** content.

- **Outcome proxy:** daily Wikipedia pageviews by country and article (Wikimedia differential-privacy dataset).
- **Treated unit:** US. **Comparison (donor) pool:** GB, CA, AU, IN, IE, NZ, plus any other country that qualifies under §7.4.
- **Pre-period:** 2023-09-20 → 2025-12-31. US data does not exist before 2023-09-20; see §9. **Post-period:** 2026 season.
- **Methods downstream (not built here):** difference-in-differences, synthetic control, triple difference (casual vs core), and a within-US event study around free or simulcast races.

The data side's job is to produce **clean, documented, reproducible panels** that the modelers can load in one line.

---

## 2. Non-goals

- No modeling or causal estimation. Only the QA/validation outputs in §7.5.
- No web scraping. Use only the APIs and official downloads listed here.
- Do not store raw Wikimedia files in git. They total about 27 GB.
- Do not hand-type data from press articles into scripts. Manual data lives in CSVs (§8).

---

## 3. Repo layout

```
f1-apple-tv/
├── README.md                     # project summary + "how to rebuild data" (one command)
├── SPEC.md                       # this file
├── config.yaml                   # all tunable parameters (§4)
├── requirements.txt
├── Makefile                      # make articles | races | pageviews | panel | qa | all
├── .gitignore                    # data/raw/, data/cache/, .venv/, __pycache__/, *.tsv
├── data/
│   ├── raw/                      # gitignored, optional temp cache (--keep-raw)
│   ├── cache/                    # gitignored, cached JSON API responses
│   ├── reference/
│   │   ├── articles_manual.csv           # MANUAL: curated seed pages (§5.2)
│   │   ├── articles.csv                  # BUILT: full article universe
│   │   ├── races.csv                     # BUILT: race calendar, 2023–2026
│   │   ├── race_controls.csv             # BUILT: race competitiveness
│   │   ├── race_exceptions_manual.csv    # MANUAL: US free / simulcast races
│   │   ├── treatment_manual.csv          # MANUAL: broadcaster × country × season
│   │   └── viewership_us_manual.csv      # MANUAL: US TV audience per race
│   └── processed/
│       ├── pageviews/YYYY-MM.parquet     # BUILT: filtered daily rows, one file per month
│       ├── country_totals_daily.parquet  # BUILT: normalization denominators
│       ├── pull_manifest.csv             # BUILT: per-day download log
│       ├── panel_daily.parquet           # BUILT: country × date × article_group
│       └── panel_race_weekend.parquet    # BUILT: country × race × article_group
├── src/
│   ├── common.py                 # config loading, HTTP session (User-Agent, retries), logging
│   ├── build_articles.py
│   ├── build_races.py
│   ├── build_race_controls.py
│   ├── pull_pageviews.py
│   ├── build_panel.py
│   └── qa.py
├── reports/qa/                   # QA outputs (markdown + PNGs)
├── notebooks/                    # modelers' space
└── docs/
    ├── data_dictionary.md        # every column of every built file
    └── data_quality_log.md       # known gaps + anything found in QA
```

**Size rule:** every committed file must be under 50 MB. Pageviews are split by month for this reason. If a file goes over, split it further; do not use Git LFS unless asked.

---

## 4. `config.yaml` (create with these defaults)

```yaml
user_agent: "UCLA-MSBA-431-F1-study/1.0 (contact: pranavpiedy@ucla.edu)"   # Wikimedia requires a descriptive UA
seasons: [2023, 2024, 2025, 2026]
pageviews:
  base_url: "https://analytics.wikimedia.org/published/datasets/country_project_page/"
  start_date: "2023-02-06"
  end_date: "2026-12-07"          # freeze; set to the last published day
  project: "en.wikipedia"
  workers: 4
  max_retries: 5
  keep_raw: false
  title_regex: "(Grand_Prix|Formula_One|Formula_1|\\bF1\\b|Motorsport|Racing|Circuit|Autodrom|Raceway|Speedway|Drive_to_Survive|Grand_Prix_Drivers)"
countries:
  treated: ["US"]
  core_donors: ["GB", "CA", "AU", "IN", "IE", "NZ"]
  auto_donor_min_coverage: 0.8    # §7.4
panel:
  weekend_window_days: [-2, 1]    # race_date-2 (Fri) .. race_date+1 (Mon), UTC dates
  baseline_window_days: [-5, -3]  # Tue-Thu of race week (the old [-14, -8] held another race weekend for 78 of 93 races)
  views_scale: 1000000            # normalized views per 1M en.wikipedia views
article_groups:                    # entity_type -> analysis group (the team may edit this)
  f1_main: casual
  casual_manual: casual
  season: casual
  race_generic: casual
  race_year: race_specific
  driver: driver
  team: team
  circuit: race_specific
  core_manual: core
  other_motorsport: control_motorsport
  other_sport: control_sport
```

---

## 5. Article universe — `src/build_articles.py`

### 5.1 Automatic sources (Jolpica, free, no key)

Base URL: `https://api.jolpi.ca/ergast/f1`. Rate limit is about 4 requests/second burst and about 200–500/hour sustained, so **cache every response** to `data/cache/jolpica/` and sleep at least 0.3 s between calls.

For each season in `seasons`:

| Endpoint | Field used | entity_type |
|---|---|---|
| `/{season}/races.json` | `Races[].url` (year-specific race page) | `race_year` |
| `/{season}/races.json` | `Races[].raceName` → generic page title (spaces → `_`) | `race_generic` |
| `/{season}/drivers.json` | `Drivers[].url` | `driver` |
| `/{season}/constructors.json` | `Constructors[].url` | `team` |
| `/{season}/circuits.json` | `Circuits[].url` | `circuit` |
| constructed | `{season}_Formula_One_World_Championship` | `season` |

Notes:
- Paginate with `?limit=100&offset=…` when `MRData.total` > limit.
- Some generic names won't resolve. Known case: 2026 round 16 is `"Bahrain Grand Prix in Malaysia"`. Log unresolved titles to `reports/qa/unresolved_titles.csv` and **don't guess**. A human adds overrides to `articles_manual.csv`.
- Strip URL-encoding and fragments (e.g. `Las_Vegas_Grand_Prix#Circuit` → `Las_Vegas_Grand_Prix`).

### 5.2 Manual seed — `data/reference/articles_manual.csv`

Create the file with this starting content. Humans will extend it.

```csv
title,entity_type,notes
Formula_One,f1_main,Main article (appears in DP data under redirect title "F1")
F1_(film),casual_manual,Apple film released June 2025 (pre-trend risk)
Formula_1:_Drive_to_Survive,casual_manual,Netflix series; S8 on Apple TV + Netflix from 2026-02-27
F1_TV,core_manual,F1's own streaming service
Formula_One_regulations,core_manual,
Formula_One_car,core_manual,
Drag_reduction_system,core_manual,
Formula_One_tyres,core_manual,
Formula_One_Group,core_manual,Liberty Media subsidiary
Cadillac_in_Formula_One,team,US team entering 2026 — flag as US-specific confound
NASCAR_Cup_Series,other_motorsport,US control
IndyCar_Series,other_motorsport,US control
MotoGP,other_motorsport,
National_Basketball_Association,other_sport,
National_Football_League,other_sport,
Premier_League,other_sport,
```

### 5.3 Resolution to stable IDs (MediaWiki API, free)

For every candidate title, call (batches of 50 titles):
```
https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=pageprops&ppprop=wikibase_item&titles=T1|T2|...
```
Record `page_id`, the canonical `title`, `item_id` (Wikidata QID from `pageprops.wikibase_item`) and the redirect source title if any. Cache responses.

### 5.4 Output — `data/reference/articles.csv`

| column | type | description |
|---|---|---|
| item_id | str | Wikidata QID (informational; **not** the join key, page_id is) |
| page_id | int | en.wikipedia page id (secondary join key) |
| title | str | canonical title |
| input_title | str | title before redirect resolution |
| entity_type | str | from §5.1/§5.2 |
| article_group | str | mapped via `config.article_groups` |
| season | int/null | for race_year, season, and season-scoped rows |
| round | int/null | for race_year |
| source | str | `jolpica` or `manual` |
| is_us_specific | bool | true for Cadillac, US race pages (Miami, United States GP, Las Vegas), US drivers |

Deduplicate on `item_id`, or on `page_id` when the QID is empty. One article may come from several seasons (e.g. a driver); keep one row and store the seasons as a `;`-joined string in `seasons_present`.

**Checks:** sanity-check at least 10 random rows by printing title → QID. `Formula_One` must resolve to **Q1968**.

---

## 6. Pageviews — `src/pull_pageviews.py`

### 6.1 Source facts (verified Nov 2026)

- One file per UTC day: `{base_url}{YYYY-MM-DD}.tsv`. The directory listing uses zero-padded dates, even though the README says `2023-2-6.csv`; trust the listing.
- Each file is about 16–25 MB and 340k–400k rows. **There is no header row.** Tab-separated, 7 columns, in this order:
  `country, country_code, project, page_id, page_title, item_id, views`
  - `views` is a noisy integer (Gaussian differential-privacy noise). The release threshold is >90 for lower-risk countries, so values near 90 are less reliable.
  - `page_title` may be a redirect title, so **never join on title**. **Join on `page_id` only** (as built): `item_id` is blank or wrong on some rows, see `docs/data_quality_log.md`.
  - Rows are sorted by country name, so non-English text at the top is normal.
- Available range: 2023-02-06 → present (published daily, about one day behind).

### 6.2 Filtering logic (streaming; never load a full file into pandas)

For each date:
1. GET with streaming (`requests`, `stream=True`). Decode as UTF-8 and iterate lines.
2. For **every** row: add `views` into `totals[(date, country_code)]` (all projects) and, if `project == en.wikipedia`, into the en.wikipedia total. Also count rows.
3. Keep a row if `project == en.wikipedia` **and** one of these is true:
   - `item_id ∈ QID set` (from articles.csv), or
   - `page_id ∈ page_id set`, or
   - `page_title` matches `config.pageviews.title_regex`.

   The regex is a deliberate **superset**, so article tiers can change later without re-downloading.
4. Kept columns: `date (date), country_code (str), country (str), page_id (int), page_title (str), item_id (str), views (int), in_article_set (bool)`.

### 6.3 Execution

- `--dates 2025-05-04,2026-05-03` runs specific days (the smoke test). `--start/--end` runs a range. The default is the config range.
- Run 4 workers in parallel. Retry with exponential backoff on 5xx or timeouts. Treat 404 as `missing`.
- **0-byte file → status `empty`**. This is known for 2026-11-08 (Brazil race day). Do not fail on it.
- Idempotent: skip dates already marked `ok` in the manifest unless `--force`.
- Write output by month to `data/processed/pageviews/YYYY-MM.parquet`. Rewrite a month file after its days finish.
- Write `country_totals_daily.parquet`: `date, country_code, country, views_all_projects, views_en, rows_all, rows_en`.
- Append each day to `pull_manifest.csv`: `date, status (ok|empty|missing|error), http_status, bytes, rows_total, rows_en, rows_kept, fetched_at_utc`.
- **Workflow:** run the smoke test first, run the §7.5 regression checks, then **ask the human** before the full run. The full run is about 1,400 files and about 27 GB of transfer, a few hours.

---

## 7. Races, controls, panels

### 7.1 `src/build_races.py` → `data/reference/races.csv`

Sources:
- Jolpica `/{season}/races.json`: round, raceName, circuitId, circuit country, date, time.
- OpenF1 `https://api.openf1.org/v1/sessions?year={season}&session_name=Race`: `date_start`, `meeting_key`, `session_key`, `is_cancelled`, `country_name`, `location`. It needs no key; sleep at least 0.35 s between calls.

Match Jolpica ↔ OpenF1 on **race date (±1 day)**. Country names can disagree; for example, 2026 Sepang appears as `country_name=Bahrain`, `location=Kuala Lumpur`. **Use the OpenF1 start time when the two disagree.** Known case: Miami 2026 is 20:00Z in Jolpica and 17:00Z in OpenF1. Record which source was used in `start_source` and list every disagreement in `reports/qa/race_time_conflicts.csv`.

Include **cancelled** races (2026 Bahrain on Apr 12 and Saudi Arabia on Apr 19) as rows with `is_cancelled=true` and no round.

Columns: `race_id` (e.g. `2026_08`), `season, round, race_name, circuit_id, circuit_country, race_date (UTC), race_start_utc, start_source, us_start_et, us_start_pt, is_sprint_weekend, is_cancelled, openf1_meeting_key, openf1_session_key, jolpica_url`, then the columns joined from `race_exceptions_manual.csv` (§8): `us_free_to_watch, us_simulcast_partner, us_tubi_altcast`.

`is_sprint_weekend` is true when Jolpica's race object has a `Sprint` key.

### 7.2 `src/build_race_controls.py` → `data/reference/race_controls.csv`

From Jolpica `/{season}/{round}/results.json` and `/{season}/{round-1}/driverStandings.json`:
`race_id, winner_driver_id, winner_constructor_id, pole_driver_id, winning_margin_s` (2nd place time minus winner time; null if unavailable), `title_gap_pts_before` (leader minus P2 before the race), `n_finishers, n_dnf, is_season_finale`.
Optional, only if time permits: the safety-car count from OpenF1 `/v1/race_control?session_key=…` (category `SafetyCar`).

### 7.3 `src/build_panel.py`

Join kept pageview rows to `articles.csv` (on `page_id` only, as built) to get `article_group`. Rows that only matched the regex go to group `unassigned` and are excluded from the panels but kept in the raw parquet.

**`panel_daily.parquet`** (country × date × article_group):
`date, country_code, article_group, views, n_articles, views_en_total, views_norm` (= views / views_en_total × `views_scale`), `is_treated, season, days_to_nearest_race, nearest_race_id`.
Also add an `f1_total` group that sums every F1 group (all groups except `control_*`).

**`panel_race_weekend.parquet`** (country × race × article_group), for non-cancelled races only:
`race_id, season, round, country_code, article_group, window` (`weekend` or `baseline`), `views_sum, views_en_total_sum, views_norm, n_days_expected, n_days_observed, has_gap` (true if any day in the window is not `ok` in the manifest, or if the US falls in the US blackout window), `is_treated, post` (season == 2026), `is_donor_core, is_donor_auto`, plus the treatment columns joined on (country_code, season) from `treatment_manual.csv`, plus the race_controls and race-exception columns.

Windows use **UTC dates** relative to `race_date`, as set in config.

### 7.4 Automatic donor eligibility

A country is `is_donor_auto = true` if its `f1_total` group appears with views > 0 in **≥ 80%** of pre-period race weekends (2023-09-20 → 2025-12-31). Write the full eligibility table to `reports/qa/donor_eligibility.csv`.

### 7.5 `src/qa.py` → `reports/qa/qa_report.md` + PNGs

**Regression checks.** These values were observed in the real files on 2026-11-16, so they must match exactly (views are fixed once published):

| date | country | item / title | views |
|---|---|---|---|
| 2025-05-04 | US | Q1968 (Formula One) | 4065 |
| 2025-05-04 | GB | Q1968 | 1444 |
| 2025-05-04 | US | 2025_Miami_Grand_Prix | 2302 |
| 2026-05-03 | US | Q1968 | 3176 |
| 2026-05-03 | US | 2026_Miami_Grand_Prix | 2292 |
| 2026-05-03 | GB | 2026_Miami_Grand_Prix | 1424 |

**Coverage checks:**
- The manifest has one row per date in range. List every status that is not `ok`.
- There are no US rows between 2023-02-06 and 2023-09-19. This is expected; fail loudly if US rows do appear, because that would mean the dataset was backfilled.
- Known missing or empty days are flagged: 2023-06-19, 2023-10-25, 2023-11-13, -17, -19, -23, -27, and 2026-11-08.
- Every race in races.csv has a weekend window for US and GB.

**Sanity plots:**
1. Weekly `f1_total` `views_norm` for US, GB, CA, AU, 2023-09 → latest.
2. US vs GB race-weekend `views_norm` by race, colored by season.
3. Number of kept rows per day (to spot pipeline breaks).

**Proxy validation (go/no-go):**
- Join `viewership_us_manual.csv` to the US `f1_total` weekend `views_norm` for 2024–2025.
- Report the Pearson and Spearman correlations of log(views_norm) with log(avg_viewers), plus a scatter plot.
- **State the result plainly:** a correlation ≥ 0.5 is a pass, < 0.5 is a fail. The team decides what to do next.

---

## 8. Manual files (humans fill these; Claude Code only creates the templates)

Create each with a header row and the example rows shown. Every data row **must** have a `source_url`.

**`race_exceptions_manual.csv`**
```csv
season,round,us_free_to_watch,us_simulcast_partner,us_tubi_altcast,source_url,notes
2026,5,false,Netflix,false,,Canadian GP simulcast on Netflix (verify URL)
2026,8,true,,false,,Austrian GP free to all US viewers in Apple TV app (verify URL)
```

**`treatment_manual.csv`**
```csv
country_code,season,broadcaster_primary,access_type,fta_races,f1tv_pro_available,source_url,notes
US,2023,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2024,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2025,ESPN/ABC,pay_tv_plus_some_fta,,true,,
US,2026,Apple TV,subscription_streaming_exclusive,,false,,F1 TV Premium bundled into Apple TV; standalone US F1 TV discontinued
GB,2023,Sky Sports,pay_tv,,true,,
IN,2023,F1 TV,subscription_streaming,,true,,FanCode from 2024
IN,2024,FanCode,subscription_streaming,,true,,
```
`access_type` must be one of: `free_to_air, pay_tv, pay_tv_plus_some_fta, subscription_streaming, subscription_streaming_exclusive, mixed`.

**`viewership_us_manual.csv`**
```csv
season,round,race_name,network,avg_viewers,peak_viewers,measurement,source_url,notes
2025,24,Abu Dhabi Grand Prix,ESPN,1500000,1800000,Nielsen Big Data + Panel,,
```

Validation in the build scripts: fail with a clear message if a manual file has an unknown `access_type`, a duplicate key, or a missing `source_url`. Empty files (header only) are allowed and produce null columns.

---

## 9. Known data issues → seed `docs/data_quality_log.md` with these

1. **US blackout:** the Wikimedia dataset has no US rows from 2023-02-06 to 2023-09-19 because of a publisher bug. The US pre-period therefore starts 2023-09-20.
2. **Missing days:** 2023-06-19, 2023-10-25, and 2023-11-13, -17, -19, -23, -27. Nov 19, 2023 is Las Vegas race day.
3. **Empty file:** 2026-11-08 (Brazil race day) was 0 bytes as of 2026-11-16. Re-check at the freeze.
4. **Bot filter change:** from 2023-05-25, a stricter human-only filter applies. Pre-May-2023 data may include bot traffic; it matters only for donors.
5. **Noise:** views carry differential-privacy noise (95% CI ±35.7 views for lower-risk countries). Aggregate across articles and days before modeling.
6. **Titles:** `page_title` can be a redirect (e.g. Formula One appears as "F1"). Always join on `item_id`/`page_id`.
7. **Race time conflicts** between Jolpica and OpenF1; OpenF1 is preferred (§7.1).
8. **Calendar:** in 2026, Bahrain and Saudi Arabia were cancelled (April), and round 16 is "Bahrain Grand Prix in Malaysia" at Sepang.

---

## 10. Build order & acceptance criteria

| Step | Command | Done when |
|---|---|---|
| 0 | scaffold repo, `requirements.txt` (python ≥3.11: pandas, pyarrow, requests, pyyaml, tqdm, matplotlib, python-dateutil), `.gitignore`, `config.yaml`, `Makefile` | `make help` lists the targets |
| 1 | `make articles` | articles.csv exists; Q1968 present; unresolved titles listed |
| 2 | `make races` + `make controls` | 4 seasons of races; cancelled rows flagged; conflicts file written |
| 3 | `make pageviews DATES=2025-05-04,2026-05-03` | **all 6 regression values in §7.5 match** |
| 4 | **ask the human**, then `make pageviews` (full run) | manifest covers the full range; non-ok days match §9 (or new ones are logged) |
| 5 | `make panel` | both panels built; donor eligibility written |
| 6 | `make qa` | qa_report.md with checks, plots, and the proxy-validation verdict (or "manual viewership file empty") |
| 7 | docs | `data_dictionary.md` covers every column; README has a one-command rebuild (`make all`) and a "load the data" snippet |

**Handoff test:** a teammate can run
```python
import pandas as pd
panel = pd.read_parquet("data/processed/panel_race_weekend.parquet")
```
and understand every column from `docs/data_dictionary.md` without asking anyone.

---

## 11. Open decisions (the team decides; implement as config, don't hard-code)

- Which `entity_type`s count as **casual** vs **core** (`config.article_groups`).
- The weekend window width (default Fri–Mon).
- Whether drivers and teams count as casual, core, or their own groups.
- Whether to add non-English donor signals later (out of scope for v1).
