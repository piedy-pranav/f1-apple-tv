# TASK (Pranav): build the modeling inputs

**For Claude Code.** Context: `CLAUDE.md`, `SPEC.md`, `docs/DECISIONS.md`, `docs/MODELING_PLAN.md` §3.
Don't change existing panels or QA. Add new scripts and files only, plus `make modeling_inputs` (depends on `panel`). Commit when done, and **ask before pushing**.

## 1. `data/reference/home_drivers.csv`
- From Jolpica `/{season}/drivers.json` (cached) and race results (`/{season}/results.json`): for each season 2023–2026, the drivers who started at least 1 race and their `nationality`.
- Map nationality → ISO-2 country code with an explicit dictionary in the script (e.g. British→GB, Dutch→NL, Monegasque→MC, Australian→AU, New Zealander→NZ, Thai→TH, Argentine→AR). Fail loudly on any unmapped nationality.
- Columns: `country_code, season, n_drivers, driver_ids, has_home_driver`.
- Print the 2025 and 2026 rows with `has_home_driver == True`.

## 2. `is_donor_primary`
- `is_donor_primary = is_donor_auto AND has_home_driver is False in BOTH 2025 and 2026 AND country_code != "IN"`.
- Add it to both existing panels and to the new outputs below. Write `reports/qa/donor_primary.csv` with every auto donor, its home-driver flags and the result. **Print the count** (expect roughly 25–35 countries).

## 3. `data/processed/panel_race_outcomes.parquet` (country × race)
For every country in the pageview data and every non-cancelled race from 2023 to 2026, use the same construction as `src/proxy_v2.py` (join on page_id; D0 = UTC race date, D1 = the day after; normalize per 1M `views_en` of that country on the same days):

| column | definition |
|---|---|
| `race_id, season, round, circuit_id, race_date, country_code` | keys |
| `O3_raw`, `O3_norm` | that year's race article + the main Formula One article, D0+D1 (**primary outcome**) |
| `O2_norm` | the race article only, D0+D1 |
| `f1_total_raw`, `f1_total_norm` | all F1 groups, Fri–Mon (same as the panel) |
| `casual_norm`, `core_norm`, `control_sport_norm`, `control_motorsport_norm` | Fri–Mon by group |
| `has_gap` | any day used for this row is not `ok`, or falls in the US blackout (same logic as the panels) |
| `in_model_window`, `is_reverse_treated`, `is_treated`, `post` | as in the panels |
| `is_donor_auto`, `is_donor_core`, `is_donor_primary` | comparison-country flags |
| `us_access_tier`, `is_big_data_panel`, `is_us_race`, `is_sprint_weekend`, `us_start_et` | race attributes (`is_big_data_panel` only meaningful for US rows with viewership) |

**Check:** for the US and the 2023-09-20 → 2025 races, `O3_norm` must equal the O3 values in `reports/qa/proxy_v2_results.csv` / the proxy v2 data. Assert this and print the max abs difference.

## 4. `data/processed/race_pairs_us.csv`
- One row per circuit that appears in both seasons of each pair: **2026↔2025** (main) and **2025↔2024** (placebo). Match on `circuit_id`. Barcelona 2026 matches the 2025 Spanish GP (same circuit); Madrid 2026 and Sepang 2026 have no pair.
- Columns: `pair` (`2026v2025` / `2025v2024`), `circuit_id, race_name_new, race_id_new, race_id_old, us_access_tier_old, us_access_tier_new, transition` (labels as in MODELING_PLAN §4A: `abc_to_paywall`, `abc_to_paid_simulcast`, `abc_to_free_altcast`, `cable_to_paywall`, `cable_to_free_main`; for the placebo pair: `abc_to_abc`, `cable_to_cable`, etc.), `has_gap_any`.
- Print the counts by transition for each pair.

## 5. Docs
- Add every new column and file to `docs/data_dictionary.md`.
- Add `make modeling_inputs` to the README rebuild commands.
- Add a line to `docs/data_quality_log.md` with the counts above.

## Done when
- [ ] All 4 outputs exist, and the O3 check passes
- [ ] Donor-primary count printed, and the list saved
- [ ] Transition counts printed (2026v2025 should show Monaco, Mexico = abc_to_paywall; Canada = abc_to_paid_simulcast; Miami, Austin = abc_to_free_altcast; Austria, Las Vegas = cable_to_free_main)
- [ ] Committed. Ask before push.
