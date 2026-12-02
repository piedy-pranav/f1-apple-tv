# Data dictionary

Every column of every built file. Known problems are in [data_quality_log.md](data_quality_log.md).

## Read this before modeling

1. **One row of a panel is not a person count.** `views` are Wikipedia pageviews with differential-privacy
   noise (95% CI about ±36 per source row in lower-risk countries). Aggregate before modeling.
2. **0 means "nothing released", not "no readers".** A page appears in a country-day only above a release
   threshold (90 views for lower-risk countries; 550 and 1000 for medium and higher risk from 2024-02-15).
   Small countries therefore have many zeros.
3. **Null means unknown.** Race windows with no observed day have null sums. In `panel_daily`, a date with
   no usable file is simply absent (no row).
4. **Filter on `has_gap == False` and `in_model_window == True`.** `has_gap` marks windows or days affected
   by missing files, partial files, or the older-method rows (threshold 450), including all US data before
   2023-09-20. `in_model_window` is false for India before 2024 (see *India* below).
5. **`baseline` is Tue-Thu of race week** (days -5 to -3, set in `config.panel`), so it never contains another
   race weekend; the QA report checks this.
6. **Dates are UTC.** A Saturday-night Las Vegas race has a Sunday `race_date`.
7. **India is reverse-treated (DECISIONS D6).** Its broadcaster changed in 2024 from F1 TV Pro only to FanCode,
   which made watching much cheaper. Use IN only from 2024-01-01 (`in_model_window`), never as a donor for a
   window that spans 2023-2024, and consider a separate 2023 vs 2024 event study. `is_reverse_treated` marks it.
8. **`NA` is Namibia.** When reading these CSVs with pandas, pass `keep_default_na=False, na_values=[""]`.

## Article groups

Set in `config.article_groups` (entity_type → group); the panels apply the current config.

| article_group | contents (default config) |
|---|---|
| `casual` | Formula One main article, season pages, generic Grand Prix pages, F1 film, Drive to Survive |
| `core` | regulations, car, DRS, tyres, Formula One Group |
| `driver` | driver pages |
| `team` | constructor pages |
| `race_specific` | year-specific race pages and circuit pages |
| `control_motorsport` | NASCAR Cup Series, IndyCar Series, MotoGP (Grand Prix motorcycle racing) |
| `control_sport` | NBA, NFL, Premier League |
| `f1_total` | computed: every group whose name does not start with `control_` |

## data/processed/panel_race_weekend.parquet

One row per **race × country × article_group × window**, for races that were not cancelled.

| column | type | description |
|---|---|---|
| race_id | str | `season_round`, e.g. `2026_08`; joins to races.csv |
| season | int | championship year |
| round | int | round number in the season |
| country_code | str | two-letter country code from the Wikimedia files |
| article_group | str | see *Article groups* |
| window | str | `weekend` (race_date −2 to +1, Fri–Mon) or `baseline` (race_date −5 to −3, Tue–Thu); set in `config.panel` |
| views_sum | int, nullable | pageviews of the group over the observed days of the window; null if none observed |
| views_en_total_sum | int, nullable | all en.wikipedia views released for the country over the same days |
| views_norm | float | views_sum / views_en_total_sum × 1,000,000; null if the denominator is null or 0 |
| n_days_expected | int | days in the window |
| n_days_observed | int | days with an `ok` file that had rows for this country |
| has_gap | bool | true if any day in the window is not `ok` in the manifest (including not yet published), is a partial or older-method day, or (US only) falls in 2023-02-06 to 2023-09-19. A country simply absent on an `ok` day does not set it: compare the two `n_days_*` columns |
| is_treated | bool | country is in `config.countries.treated` (US); not a post × treated indicator |
| is_reverse_treated | bool | country is in `config.countries.reverse_treated` (India): its broadcast got cheaper in 2024 (D6) |
| in_model_window | bool | false for India (`IN`) when `race_date` < 2024-01-01 (`config.countries.model_start`), true otherwise. Filter on it |
| us_access_tier | str, nullable | how the **US** could watch this race live; same on every country's rows. See *US access tiers* below |
| post | bool | season == 2026 |
| is_donor_core | bool | country is in `config.countries.core_donors`, except India (reverse-treated, so not a donor over a period that includes 2023) |
| is_donor_auto | bool | non-treated country with `f1_total` views > 0 in at least 80% of race weekends dated 2023-09-20 to 2025-12-31; India excluded for the same reason |
| is_donor_primary | bool | **primary comparison pool**: `is_donor_auto` and no driver from the country started a race in 2025 or 2026 (`home_drivers.csv`) and not India. 32 countries |
| broadcaster_primary | str, nullable | main broadcaster that country and season (treatment_manual.csv) |
| access_type | str, nullable | `free_to_air`, `pay_tv`, `pay_tv_plus_some_fta`, `subscription_streaming`, `subscription_streaming_exclusive` or `mixed` |
| fta_races | int, nullable | number of free-to-air races |
| f1tv_pro_available | bool, nullable | F1 TV Pro sold in that country and season |
| treatment_source_url | str, nullable | source of the four treatment columns |
| treatment_notes | str, nullable | free-text note from the manual file |
| race_name | str | Jolpica race name |
| race_date | date | UTC date of the race start |
| is_sprint_weekend | bool | the weekend had a sprint |
| winner_driver_id | str, nullable | Jolpica driver id of the winner; this and the next six columns are null before results exist |
| winner_constructor_id | str, nullable | Jolpica constructor id of the winner |
| pole_driver_id | str, nullable | driver who started from grid position 1 (can differ from the fastest qualifier after penalties) |
| winning_margin_s | float, nullable | second place time minus winner time, seconds; null if P2 was lapped or has no time |
| title_gap_pts_before | float, nullable | championship leader's points minus second's after the previous round; null for round 1 |
| n_finishers | int, nullable | drivers with status Finished or Lapped (excludes non-starters and disqualified) |
| n_dnf | int, nullable | drivers who started and did not finish, even if classified (excludes non-starters and disqualified) |
| is_season_finale | bool | last round of the season's calendar |
| us_free_to_watch | bool, nullable | race free to watch in the US (race_exceptions_manual.csv). Describes the **US** broadcast, on every country's rows |
| us_simulcast_partner | str, nullable | US simulcast partner; same caveat |
| us_tubi_altcast | bool, nullable | US Tubi alternate broadcast; same caveat |

Null in the manual-file columns means "not entered", not "false". The race exception file lists only the races
with an exception, so a race it does not list was not free and had no simulcast partner or altcast
(`us_access_tier` treats blanks that way).

### US access tiers

Derived per race from `race_exceptions_manual.csv` by `common.us_access_tier` (in `races.csv` and both panels).
`us_free_to_watch = true` means a free way to watch the live race existed in the US: the Apple TV app, Tubi, ABC
broadcast TV or Univision (D4).

| us_access_tier | rule | races |
|---|---|---|
| `free_broadcast_abc` | season ≤ 2025 and free | 15 (5 per season 2023-25) |
| `cable_espn` | season ≤ 2025 and not free (ESPN, ESPN2) | 55 |
| `free_main_feed` | 2026, free and no altcast (Austria), or Las Vegas (round 21: fully free plus Tubi) | 2 |
| `free_altcast_only` | 2026, Tubi altcast free but the main Apple TV feed needed a subscription (Miami, Austin) | 2 |
| `paid_simulcast` | 2026, simulcast partner Netflix (Canada) | 1 |
| `paywalled` | all other 2026 races (Apple TV subscription) | 18 |

The tier is null for cancelled races (in `races.csv`). Race counts are held races, 2023-2026.

## data/processed/panel_daily.parquet

One row per **date × country × article_group**. Every group is present for every country-date that has data.

| column | type | description |
|---|---|---|
| date | date | UTC day |
| country_code | str | two-letter country code |
| article_group | str | see *Article groups* |
| views | int | pageviews of the group's articles; 0 if none released |
| n_articles | int | distinct articles of the group with a released row |
| views_en_total | int | all en.wikipedia views released for the country that day |
| views_norm | float | views / views_en_total × 1,000,000; null if the denominator is 0 |
| is_treated | bool | country is in `config.countries.treated` |
| season | int | calendar year of `date` |
| days_to_nearest_race | int | race_date − date for the closest non-cancelled race: **positive = race ahead**, negative = race passed; ties go to the upcoming race |
| nearest_race_id | str | race_id of that race |
| has_gap | bool | partial or older-method file that day, or (US) 2023-02-06 to 2023-09-19 |
| is_reverse_treated | bool | country is India (D6) |
| in_model_window | bool | false for India before 2024-01-01 |
| is_donor_primary | bool | country is in the primary comparison pool (see the race-weekend panel) |
| us_access_tier | str | US access tier of `nearest_race_id` (see *US access tiers*); not specific to the weekend window |

## data/processed/panel_race_outcomes.parquet

One row per **country × race** for every held race 2023-2026 (`make modeling_inputs`, `src/build_modeling_inputs.py`). The
modeling outcomes. Built like `src/proxy_v2.py`: pages join on `page_id`, **D0** = UTC `race_date`, **D1** = the day after,
and `_norm` = views per 1M en.wikipedia views of that country over the same days. 0 means below the release threshold;
null means no data. **Always filter `has_gap == False` and `in_model_window == True`.**

| column | type | description |
|---|---|---|
| race_id, season, round, circuit_id, race_date, country_code | | keys; `circuit_id` is Jolpica's |
| O3_raw, O3_norm | float | **primary outcome**: that year's race article (`race_year`) + the main Formula One article (Q1968), D0 + D1. Null if the race has no race article, or the country has no data on D0 or D1 |
| O2_norm | float | the race article only, D0 + D1 |
| f1_total_raw, f1_total_norm | Int64, float | all F1 groups, Fri-Mon (race_date −2 to +1); identical to the race-weekend panel |
| casual_norm, core_norm, control_sport_norm, control_motorsport_norm | float | `views_norm` of that article group, Fri-Mon |
| has_gap | bool | as in the race-weekend panel (Fri-Mon window, a superset of D0 + D1) |
| in_model_window, is_reverse_treated, is_treated, post | bool | as in the race-weekend panel |
| is_donor_auto, is_donor_core, is_donor_primary | bool | comparison-country flags (country level) |
| us_access_tier | str | US access tier of the race (same on every country's row) |
| is_big_data_panel | boolean | race-level: the US audience was measured with Nielsen Big Data + Panel (D2). True/False only for races with a viewership row; null otherwise |
| is_us_race | bool | race held in the US (Miami, Austin, Las Vegas) |
| is_sprint_weekend | bool | sprint weekend |
| us_start_et | str | race start in US Eastern time, with offset |

Check built in: for the US and the proxy-v2 races (2023-09-20 to 2025), `O3_norm` equals the proxy-v2 value (max absolute
difference 0).

## data/processed/race_pairs_us.csv

One row per circuit that hosted a race in both seasons of a pair. `2026v2025` is the main comparison and `2025v2024` the
placebo. Pairs match on `circuit_id`; Madrid 2026 and Sepang 2026 have no pair.

| column | type | description |
|---|---|---|
| pair | str | `2026v2025` or `2025v2024` |
| circuit_id | str | circuit shared by both races |
| race_name_new, race_id_new, race_id_old | str | the later race (name, id) and the earlier race (id) |
| us_access_tier_old, us_access_tier_new | str | US access tier of each |
| transition | str | `<old>_to_<new>`: old is `abc` or `cable`; new is `paywall`, `paid_simulcast`, `free_altcast`, `free_main`, `abc` or `cable` |
| has_gap_any | bool | either race has a US gap (`has_gap`) |

## data/processed/pageviews/YYYY-MM.parquet

Filtered source rows: en.wikipedia rows whose `page_id` or `item_id` is in the article set **or** whose
title matches `config.pageviews.title_regex`. One row per date × country × page.

| column | type | description |
|---|---|---|
| date | date | UTC day |
| country_code | str | two-letter country code |
| country | str | country name |
| page_id | int | en.wikipedia page id |
| page_title | str | a title for the page, **possibly any redirect to it**: never join on it |
| item_id | str | Wikidata QID as written in the file: **unreliable** (blank, outdated or wrong for some rows) |
| views | int | noisy pageview count |
| in_article_set | bool | `page_id` was in articles.csv **when downloaded**; the panels re-match with the current file |
| low_coverage | bool | partial or older-method data (`config.data_quality`) |

To assign articles, use `common.match_articles`, which joins on **`page_id` only**. Unmatched rows are
`unassigned` and are not in the panels.

## data/processed/country_totals_daily.parquet

One row per date × country, computed over **all** rows of the source file (the denominators).

| column | type | description |
|---|---|---|
| date | date | UTC day |
| country_code | str | two-letter country code |
| country | str | country name |
| views_all_projects | int | released views, all Wikimedia projects |
| views_en | int | released views, en.wikipedia only |
| rows_all | int | source rows, all projects |
| rows_en | int | source rows, en.wikipedia |
| min_views | int | smallest `views` of any row (shows the release threshold in force) |
| low_coverage | bool | partial or older-method data |

## data/processed/pull_manifest.csv

One row per requested date (the latest attempt).

| column | type | description |
|---|---|---|
| date | date | UTC day |
| status | str | `ok`, `empty` (0-byte file), `missing` (HTTP 404) or `error` |
| http_status | int | response code |
| bytes | int | bytes read after decompression |
| rows_total | int | rows in the file |
| rows_en | int | en.wikipedia rows |
| rows_kept | int | rows written to the monthly parquet |
| fetched_at_utc | str | time of the attempt |

## data/reference/articles.csv

One row per article.

| column | type | description |
|---|---|---|
| item_id | str | Wikidata QID (not used to join pageviews) |
| page_id | int | en.wikipedia page id (**the pageview join key**) |
| title | str | canonical title |
| input_title | str | title before redirect resolution |
| entity_type | str | `f1_main`, `casual_manual`, `core_manual`, `season`, `race_generic`, `race_year`, `driver`, `team`, `circuit`, `other_motorsport`, `other_sport` |
| article_group | str | group under the config at build time |
| season | int, nullable | season pages and year race pages from Jolpica; null for manual rows |
| round | int, nullable | year race pages from Jolpica |
| source | str | `jolpica` or `manual` |
| is_us_specific | bool | Cadillac and Haas, US race pages (Miami, United States, Las Vegas), US circuit pages (Miami International Autodrome, Circuit of the Americas) and American drivers |
| seasons_present | str | `;`-joined seasons in which Jolpica lists it; empty for manual-only rows |

## data/reference/races.csv

One row per race, **including cancelled races**.

| column | type | description |
|---|---|---|
| race_id | str | `season_round`; cancelled races are `season_C1`, `season_C2`, … |
| season | int | championship year |
| round | int, nullable | null for cancelled races |
| race_name | str | race name (OpenF1 meeting name for cancelled races) |
| circuit_id | str | Jolpica circuit id |
| circuit_country | str | circuit country as Jolpica names it |
| race_date | date | UTC date of `race_start_utc` |
| race_start_utc | datetime | scheduled or actual start, UTC |
| start_source | str | `both` (sources agree), `openf1` (they differ, or cancelled), `jolpica` (no OpenF1 session) |
| us_start_et | datetime | start in US Eastern time, with offset |
| us_start_pt | datetime | start in US Pacific time, with offset |
| is_sprint_weekend | bool, nullable | null for cancelled races |
| is_cancelled | bool | the race did not take place |
| openf1_meeting_key | int | OpenF1 meeting |
| openf1_session_key | int | OpenF1 race session |
| jolpica_url | str, nullable | Wikipedia URL as Jolpica gives it |
| us_free_to_watch | bool, nullable | from race_exceptions_manual.csv |
| us_simulcast_partner | str, nullable | from race_exceptions_manual.csv |
| us_tubi_altcast | bool, nullable | from race_exceptions_manual.csv |
| us_access_tier | str, nullable | derived, see *US access tiers* |

The three exception columns are copied when `make races` runs; `us_access_tier` is derived from them (null for
cancelled races, see *US access tiers* under the race-weekend panel).

## data/reference/race_controls.csv

One row per held (not cancelled) race. Columns `race_id`, `winner_driver_id`, `winner_constructor_id`,
`pole_driver_id`, `winning_margin_s`, `title_gap_pts_before`, `n_finishers`, `n_dnf` and
`is_season_finale` are defined as in the race-weekend panel above. The optional safety-car count is not
built.

## data/reference/home_drivers.csv

Countries with a driver in each season (`src/build_home_drivers.py`, from Jolpica). A driver counts for a season if they
started at least one race that season (reserve drivers who never raced are excluded). Nationality is mapped to an ISO-2
code with an explicit table in the script; an unmapped nationality stops the build. 2026 covers rounds already run.

| column | type | description |
|---|---|---|
| country_code | str | two-letter code of the drivers' nationality |
| season | int | 2023-2026 |
| n_drivers | int | drivers of that nationality who started a race |
| driver_ids | str | `;`-joined Jolpica driver ids |
| has_home_driver | bool | always true: a country-season not listed has no home driver |

## Manual files (data/reference/)

**Source of truth: `data/reference/f1_manual_files.xlsx`** (DECISIONS D9). `make manual` (`src/import_manual.py`)
writes the three CSVs below, keeping only these columns, dropping the review columns and the WEAK_SOURCE and
EXCLUDED viewership rows (D8). **Never edit the CSVs by hand.** Every data row has a `source_url`. Row counts after
import: viewership 52, treatment 28, exceptions 20.

| file | columns |
|---|---|
| articles_manual.csv | `title` (Wikipedia title), `entity_type`, `notes` |
| race_exceptions_manual.csv | key `season`, `round`; `us_free_to_watch`, `us_simulcast_partner`, `us_tubi_altcast`, `source_url`, `notes` |
| treatment_manual.csv | key `country_code`, `season`; `broadcaster_primary`, `access_type`, `fta_races`, `f1tv_pro_available`, `source_url`, `notes` |
| viewership_us_manual.csv | key `season`, `round`; `race_name`, `network`, `avg_viewers` (race-only average audience when the source gives it, D1), `peak_viewers` (whole numbers), `measurement` (free text; model with `is_big_data_panel` instead), `source_url`, `notes` |

Derived when loading (`common.load_viewership`, not a CSV column): **`is_big_data_panel`** (bool), true when
`measurement` contains "Big Data" (case-insensitive). Nielsen changed its method in 2025 (D2): 5 races are true
(2025 Azerbaijan, United States, Las Vegas, Qatar, Abu Dhabi). Show results with and without them or use a dummy.

## QA outputs (reports/qa/)

| file | columns / contents |
|---|---|
| qa_report.md, *.png | check summary, tables and plots |
| donor_eligibility.csv | `country_code`, `country`, `n_pre_weekends` (race weekends in the pre-period), `n_weekends_with_views` (with `f1_total` views > 0), `coverage` (ratio), `is_treated`, `is_donor_core`, `is_donor_auto`, `has_home_driver_2025`, `has_home_driver_2026`, `is_donor_primary` |
| donor_primary.csv | every `is_donor_auto` country (46) with `country_code`, `country`, `coverage`, `has_home_driver_2025`, `has_home_driver_2026`, `is_donor_primary` |
| unresolved_titles.csv | `input_title`, `entity_type`, `source`, `season`, `round`, `reason` (`no_url_in_jolpica`, `url_not_en_wikipedia`, `page_missing`, `redirect_to_section`), `detail` (redirect target), `ref` (originating record) |
| title_redirects.csv | accepted redirects: `input_title`, `resolved_title`, `section`, `entity_type`, `ref` |
| article_type_conflicts.csv | pages reached by several entity types: `title`, `kept_entity_type`, `all_entity_types`, `refs` |
| race_time_conflicts.csv | `race_id`, `season`, `round`, `race_name`, `jolpica_start_utc`, `openf1_start_utc`, `diff_minutes` (OpenF1 − Jolpica), `used` |
