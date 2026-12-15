# NEXT STEPS: manual data import → final QA → handoff

**For Claude Code.** Execute tasks 1–7 in order. Commit after each task. Ask before any step marked ⚠️.
Context: `SPEC.md` (pipeline) and `docs/DECISIONS.md` (data decisions D1–D9). DECISIONS.md overrides SPEC.md wherever the two conflict.

---

## Task 1: Import the manual workbook (D8, D9)

Create `src/import_manual.py` and a `make manual` target. Make `panel` depend on `manual`.

- **Input:** `data/reference/f1_manual_files.xlsx`, with sheets `viewership_us_manual`, `treatment_manual`, `race_exceptions_manual` (ignore `_legend`).
- **Outputs:** overwrite `data/reference/viewership_us_manual.csv`, `treatment_manual.csv`, `race_exceptions_manual.csv`.

Rules:
1. Keep only the CSV columns defined in SPEC §8, in that order. Drop `review_status`, `second_source_url` and `reviewer_ok`.
2. **Viewership:** drop rows where `review_status == "WEAK_SOURCE"`. Expect 3: 2024 R5, 2024 R13, 2025 R4. Keep everything else, including the 2024 R16 CONFLICT row. Log what was dropped.
3. **Types:**
   - `season`, `round`, `avg_viewers`, `peak_viewers`, `fta_races` → integers. Blanks stay empty; never write `1347000.0`.
   - Booleans → lowercase `true`/`false`. Excel may store them as TRUE/True/1.
   - Strip whitespace.
4. **Validate, and fail with a clear message on any problem:**
   - Primary keys are unique: (season, round) in viewership and exceptions; (country_code, season) in treatment.
   - Every row has a `source_url`.
   - `access_type` is one of the allowed values.
   - Every (season, round) exists in `races.csv`.
5. **Expected row counts after import:** viewership 53, treatment 28, exceptions 20. Print them.

## Task 2: Derived columns (D2, D4, D6)

Add these in `build_panel.py`, or in a small helper the panel builder calls. Also add them to `races.csv` or the panels as noted.

1. **Viewership:** `is_big_data_panel` = `measurement` contains "Big Data" (case-insensitive). Expect 5 true.
2. **US access tier, per race** (put it in `races.csv` and carry it into both panels):
   ```
   us_access_tier =
     season <= 2025 and us_free_to_watch  -> "free_broadcast_abc"
     season <= 2025                       -> "cable_espn"
     season == 2026 and us_free_to_watch and not us_tubi_altcast -> "free_main_feed"   # Austria
     season == 2026 and us_free_to_watch and us_tubi_altcast and round == 21 -> "free_main_feed"   # Las Vegas: fully free plus Tubi
     season == 2026 and us_tubi_altcast   -> "free_altcast_only"      # Miami, Austin
     season == 2026 and us_simulcast_partner == "Netflix" -> "paid_simulcast"   # Canada
     season == 2026                       -> "paywalled"
   ```
   Print a count per tier per season. Expected for 2026: free_main_feed 2, free_altcast_only 2, paid_simulcast 1, rest paywalled.
3. **India window (D6):** add a panel column `in_model_window` (bool). It is false for `country_code == "IN"` with `date < 2024-01-01`, and true otherwise. Also add `is_reverse_treated` = true for IN rows (documentation for the modelers). Exclude IN from `is_donor_core` and `is_donor_auto` when computing eligibility over windows that include 2023.

## Task 3: Leftover fixes from the last review (skip any already done; say which)

1. `config.yaml`: `baseline_window_days: [-5, -3]` (Tue–Thu of race week).
2. `is_us_specific = true` also for Haas F1 Team and the US circuit pages (Miami International Autodrome, Circuit of the Americas, Las Vegas Strip Circuit).
3. Update `SPEC.md` so it reflects what was actually built: page_id joins, the gap flags, any departures recorded in `docs/data_quality_log.md`, and a pointer to `docs/DECISIONS.md`.

## Task 4: Rebuild + proxy validation

Run `make manual panel qa`. Extend the proxy-validation section of `reports/qa/qa_report.md`:
- **Sample:** 2023-09-20 → 2025-12-31, US, `f1_total` weekend `views_norm`, excluding `has_gap` races.
- Report Pearson and Spearman correlations of log(views_norm) vs log(avg_viewers), with N, for each of:
  - **(a)** all races;
  - **(b)** excluding `is_big_data_panel` races;
  - **(c)** excluding the 2024 R16 CONFLICT row;
  - **(d)** ABC races only and cable races only (descriptive).
- Scatter plot colored by `us_access_tier` (pre-2026 tiers only).
- Verdict line, using SPEC rules (≥0.5 PASS, SPLIT if only one passes) on spec (a). Also state whether (b) and (c) change the verdict.
- Do **not** model 2026 effects. That's the modelers' job.

## Task 5: Docs

1. Copy `DECISIONS.md` (provided by Pranav) to `docs/DECISIONS.md` if it isn't there.
2. `docs/data_dictionary.md`: add every new column (`is_big_data_panel`, `us_access_tier`, `in_model_window`, `is_reverse_treated`) and the manual-file columns.
3. `README.md`:
   - Add a section "**For modelers: read this first**" with 6 bullets: filter `has_gap == False` and `in_model_window == True`; 0 views means "below the release threshold"; India is reverse-treated (D6); `us_access_tier` meanings; the Nielsen method change (D2); join keys.
   - Add a 5-line load snippet for both panels.

## Task 6: ⚠️ Push + tag (ask first)

1. Check that every committed file is under 50 MB and that `data/raw/` and `data/cache/` are gitignored.
2. `git push origin main`. Tag `v1.0-data`.
3. Print the commands Pranav needs to add collaborators (Forum, Yash). Don't run anything that needs their usernames; ask for them.

## Task 7: ⚠️ Data freeze on Dec 8 (run on/after 2026-12-08 only)

> **Cancelled 2026-12-14 (DECISIONS.md D13).** The final data is the 2026-11-29 pull (`v1.0-data`); Brazil, Qatar and Abu Dhabi 2026 are left out.

1. `make all REFRESH=1`. Check that `2026-12-06.tsv` (Abu Dhabi) and `2026-12-07.tsv` are `ok` in the manifest, and re-check `2026-11-08.tsv` (empty earlier).
2. If `articles.csv` changed, run `make pageviews FORCE=1`, then `make panel qa`.
3. Add the Abu Dhabi 2026 row to `races.csv` checks. Confirm 2026 has 23 held races, or 22 if Abu Dhabi data is missing.
4. Commit, push, tag `v1.1-data-freeze`. After this tag, no data changes without a DECISIONS.md entry.

---

## Done = handoff checklist
- [ ] 3 manual CSVs generated from the xlsx, with counts 53 / 28 / 20
- [ ] Panels include `us_access_tier`, `in_model_window`, `is_reverse_treated`, and the treatment columns
- [ ] QA report shows the proxy verdict with variants (a)–(d)
- [ ] README "For modelers" section + data dictionary updated
- [ ] Pushed, tagged `v1.0-data`, collaborators invited
- [ ] Dec 8: `v1.1-data-freeze`
