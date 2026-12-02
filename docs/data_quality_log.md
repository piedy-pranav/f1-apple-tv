# Data quality log

## Known issues (seeded from SPEC.md §9)

1. **US blackout:** the Wikimedia dataset has no US rows from 2023-02-06 to 2023-09-19 because of a publisher bug. The US pre-period therefore starts 2023-09-20.
2. **Missing days:** 2023-06-19, 2023-10-25, and 2023-11-13, -17, -19, -23, -27. Nov 19, 2023 is Las Vegas race day.
3. **Empty file:** 2026-11-08 (Brazil race day) was 0 bytes as of 2026-11-16. Re-check at the freeze.
4. **Bot filter change:** from 2023-05-25, a stricter human-only filter applies. Pre-May-2023 data may include bot traffic; it matters only for donors.
5. **Noise:** views carry differential-privacy noise (95% CI ±35.7 views for lower-risk countries). Aggregate across articles and days before modeling.
6. **Titles:** `page_title` can be a redirect (e.g. Formula One appears as "F1"). Always join on `item_id`/`page_id`.
7. **Race time conflicts** between Jolpica and OpenF1; OpenF1 is preferred (§7.1).
8. **Calendar:** in 2026, Bahrain and Saudi Arabia were cancelled (April), and round 16 is "Bahrain Grand Prix in Malaysia" at Sepang.

## Differences from the spec (found 2026-11-29) and team decisions

Where these conflict with SPEC.md or with the seeded list above, this section is current.

### Pageview dataset
- **A. US rows exist inside the "blackout" (corrects item 1).** 2023-02-06 → 2023-09-19 files contain US
  rows, but only with views ≥ 450 (normal release threshold: ≥ 90, which US rows follow from 2023-09-20).
- **B. The seven "missing" days have files (corrects item 2).** They are 6–7 MB; rows checked on 2023-06-19
  have a minimum of 450. The dataset README describes them as partial replacements built with the older
  (pre-2023) method.
- **Decision (A, B):** keep these rows, flag them `low_coverage`, set `has_gap=true` in the panels, keep the
  US pre-period starting 2023-09-20. QA fails only if a US row before 2023-09-20 is below 450.
  Parameters: `config.data_quality`.
- **C. New: 2026-03-03** is unusually small (11 MB; about 40% fewer US en.wikipedia rows than the day before)
  at the normal threshold. Treated as a gap (`config.data_quality.partial_days`).
- **D. `page_title` can be any redirect, not only a nickname.** In 2023 files, page_id 10854 (Formula One)
  appears under season-championship titles. Matching is always on IDs.

### Article universe (`reports/qa/unresolved_titles.csv`)
- **E. Section redirects** are logged as unresolved (decision), except `MotoGP` →
  `Grand_Prix_motorcycle_racing` (`config.articles.allowed_section_redirects`). Currently rejected:
  `2026_Abu_Dhabi_Grand_Prix` (re-check at the freeze with `make articles REFRESH=1`) and `F1_TV`
  (so the `core` group has no F1 TV article).
- **F. No Jolpica URL** for seven 2025 drivers: Drugovich, Dunne, Fuoco, A. Leclerc, Martins, O'Ward, Shields.
- **G. Missing page:** Jolpica's 2026 R7 URL `2026_Barcelona-Catalunya` does not exist.
- **H. "Bahrain Grand Prix in Malaysia" does resolve** (unlike SPEC §5.1), to the 2026 race page; it is kept
  as `race_year`.
- **Overrides added 2026-11-29** (approved) for F and G: the seven drivers and
  `2026_Barcelona-Catalunya_Grand_Prix` (manual rows, so no season/round). They stay listed in the
  unresolved report because Jolpica itself is unchanged.
- Humans can add others to `articles_manual.csv`. Do it **before** a full pageview run: a title added
  later is only in the stored rows if it matched `title_regex`.

### Calendar
- **I.** OpenF1 also lists a cancelled 2023 Emilia Romagna (Imola) race; it is kept as a cancelled row.

### Manual files (SPEC §8)
- **J.** The §8 example rows have no `source_url`, which §8 says must fail the build. **Decision:** the files
  ship with headers only; examples are in `docs/manual_file_examples.md`.

### Found in the step 3 smoke test
- **K. Quoted fields.** The files write an empty `item_id` as two quote characters (`""`), and wrap titles
  that contain a quote in quotes with backslash escapes. The puller removes this quoting.
- **L. Blank or older `item_id`.** Some rows for pages in the article set have no QID
  (`2026_Miami_Grand_Prix` on 2026-05-03) or a different one (`Scuderia_AlphaTauri`, `Sauber`). Rows are
  matched on `item_id`, then `page_id` (`common.match_articles`).
- **M. Extra columns.** `pageviews/*.parquet` has `low_coverage`; `country_totals_daily.parquet` has
  `min_views` and `low_coverage`.

### Found after the full pull
- **N. Wrong `item_id` values, 2026-07-17 → 09-30 (post-treatment period).** Unrelated pages carry the
  QIDs of F1 articles: 344 rows, 9 pages, about 176,000 views, mostly `Hal_Jordan` tagged as Lance
  Stroll. Joining on `item_id` first raised US F1 views in that window by 7.3% and US driver views by 11%.
  Some genuine pages (e.g. Premier League, Silverstone) carry unexpected QIDs in the same months.
- **Decision (replaces SPEC §6.1/§7.3 and item 6):** join pageviews to articles on **`page_id` only**.
  In the data pulled on 2026-11-29 every row that matched only by `item_id` was one of these wrong rows.
  QA lists any such rows so new cases can be reviewed.
- **O. Stray sub-450 US rows in the blackout window (refines item A).** 53 rows with 90–103 views on 48
  days between 2023-02-06 and 2023-09-19 (at most 2 per day, all projects; none in the article set).
  **Decision:** QA warns on them and fails only if a US day in the window exceeds
  `config.data_quality.us_window_max_rows` (70,000) rows.
- **P. 2023-02-06**, the dataset's first day, has about 72% of the typical row count. Not added to
  `config.data_quality` (it is outside every race window), so QA lists it as a warning.
- **Q. Baseline windows are often not quiet.** For 78 of 93 races, another race weekend falls inside days
  −14 to −8. Treat the `baseline` window with care or change `config.panel.baseline_window_days`.
  **Resolved 2026-12-01:** the window is now days −5 to −3 (Tue–Thu of race week); QA finds 0 of 93 races with another
  race weekend inside it.
- **R. Proxy validation (2026-12-01) fails.** US `f1_total` weekend `views_norm` vs average US TV audience, races
  2023-09-20 to 2025-12-31, N = 50: Pearson 0.348, Spearman 0.430 on log values (threshold 0.5) -> FAIL. Dropping the
  five Nielsen Big Data races (N = 45) or the Italy 2024 CONFLICT row (N = 49) does not change it. ABC races only
  (N = 12) pass (0.776 / 0.823); cable races only (N = 38) fail (0.345 / 0.438). See the QA report; the go/no-go
  decision is the team's.
- **S. Manual data** now comes from `data/reference/f1_manual_files.xlsx` through `make manual` (DECISIONS D8, D9):
  three WEAK_SOURCE viewership rows are dropped, giving 53 / 28 / 20 rows. The race exceptions file lists only races
  with an exception, so unlisted races get a blank `us_free_to_watch` (the tier treats blanks as not free).
- **T. Modeling inputs (2026-12-01).** D8 now also excludes Italy 2024 (52 viewership rows); proxy v2 N = 51, coefficient
  0.455, p < 0.001, dR2 0.090 (PASS). `home_drivers.csv`: 14 countries with a home driver in 2025, 16 in 2026.
  `is_donor_primary`: 32 of 46 auto donors (14 dropped: AR, AU, BR, CA, DE, ES, FI, FR, GB, IT, JP, MX, NZ, TH).
  `panel_race_outcomes.parquet`: 22,692 rows (93 races x 244 countries); US O3 matches proxy v2 exactly.
  `race_pairs_us.csv`: 2026v2025 21 pairs (cable_to_paywall 14, abc_to_paywall 2, abc_to_free_altcast 2,
  cable_to_free_main 2, abc_to_paid_simulcast 1), 3 of them with a US gap (Brazil, Qatar, Abu Dhabi: file not yet
  published or empty); 2025v2024 24 pairs (cable_to_cable 19, abc_to_abc 5). The 2026 pairs for Brazil, Qatar and
  Abu Dhabi will change at the data freeze.

