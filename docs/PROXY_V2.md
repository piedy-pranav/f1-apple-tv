# TASK: Proxy validation v2 (+ 2026 decline diagnostic)

**For Claude Code.** Self-contained task. Context: `SPEC.md`, `docs/DECISIONS.md`, `reports/qa/qa_report.md`.
Do **not** modify the existing panels, `qa.py`, or `qa_report.md`. Create new files only (listed below). Commit when done.

## Why
The v1 proxy check failed: US `f1_total` weekend pageviews vs Nielsen race audiences, 2023-09 → 2025, N = 50, Pearson 0.35, Spearman 0.43. It **passed for ABC races** (N = 12, 0.78 / 0.82).

The hypothesis: v1 was too blunt. Summing all F1 articles over Fri–Mon dilutes the signal, and TV audiences depend heavily on **US start time** (1–3am ET cable races), while Wikipedia lookups do not. v2 tests that with a sharper outcome and controls. Every specification gets reported, and the primary one is fixed in advance (below) so we aren't choosing the result after seeing it.

## Deliverables
- `src/proxy_v2.py`, plus a `make proxy2` target. Add `statsmodels` to `requirements.txt`.
- `reports/qa/proxy_v2.md`: the report.
- `reports/qa/proxy_v2_results.csv`: one row per (outcome, model, sample) with every statistic.
- `reports/qa/proxy_v2_scatter.png`, `reports/qa/proxy_v2_residuals.png`, `reports/qa/decline_2026.png`.

---

## Part A: Proxy validation v2

### A1. Sample
Use the same sample as v1:
- US only
- races with `race_date` from 2023-09-20 to 2025-12-31
- races with a non-empty `avg_viewers` in `viewership_us_manual.csv`
- excluding races where any day of the window used has a manifest status other than `ok`

Report N for every specification (it can differ by outcome window).

### A2. Outcomes (US pageviews; build from `data/processed/pageviews/*.parquet` + `articles.csv` + `races.csv`, joining on `page_id` as the panels do)
Use the UTC `race_date` from `races.csv`. Define `D0` = race date and `D1` = the day after. Normalize each value as views / US `views_en` on the same days × 1e6 (from `country_totals_daily.parquet`). Also keep the raw version.

| id | definition |
|---|---|
| O1 | `f1_total`, weekend window Fri–Mon (= v1 outcome, for reference) |
| O2 | That year's race article (`entity_type == race_year`, matching season + round), D0 + D1 |
| **O3 (primary)** | O2 + the main Formula One article (Q1968's page_id), D0 + D1 |
| O4 | That year's race article, D0 only |
| O5 | O3 but D1 only (the "checked results the next morning" test) |

If a race has no race_year article row, mark it missing for O2–O5 and list it in the report.

### A3. Covariates (per race)
- `start_bucket` from `us_start_et` hour: `overnight` (00–05), `morning` (06–11), `afternoon_evening` (12–23). Also keep the hour as an integer.
- `is_sprint_weekend`
- `network_group`: `ABC` if `network` contains "ABC", else `ESPN_cable`
- `season` (fixed effects)
- `is_big_data_panel` (D2)
- `is_us_race` (Miami, United States/Austin, Las Vegas)

### A4. Models (OLS, HC1 robust SEs, `statsmodels`)
For each outcome O1–O5:
- **M0** (timing/network only): `log(avg_viewers) ~ C(start_bucket) + is_sprint_weekend + C(network_group) + C(season) + is_big_data_panel + is_us_race`
- **M1** (adds pageviews): M0 + `log(outcome_norm)`
- **M2** (simple): `log(avg_viewers) ~ log(outcome_norm)`, plus Pearson and Spearman correlations (comparable with v1)

Report for M1: the coefficient on log(pageviews), its SE, p-value, the M0 R², the M1 R², **ΔR² = R²(M1) − R²(M0)**, and the partial correlation of log(pageviews) with log(viewers) given the M0 controls.

**Robustness for the primary outcome O3 / M1 only:**
1. ESPN cable races only (drop `C(network_group)`)
2. Without `is_big_data_panel` races
3. Without 2024 R16 (Italy, CONFLICT row)
4. Without the 3 most influential races by Cook's distance (list them)
5. Using raw instead of normalized pageviews

### A5. Decision rule (fixed in advance)
Apply it to **O3, M1, full sample**:
- **PASS:** coefficient > 0, p < 0.05, **and** ΔR² ≥ 0.05
- **WEAK:** coefficient > 0 and p < 0.10, or PASS holds only on another outcome (O2/O4/O5)
- **FAIL:** otherwise

Also state in one line whether the primary result survives robustness checks 1–5. Do not change the rule after seeing the results.

### A6. Plots
- `proxy_v2_scatter.png`: log(O3) vs log(avg_viewers), colored by `start_bucket`, with ABC races as a distinct marker, plus the fitted M2 line.
- `proxy_v2_residuals.png`: M0 residuals (viewers not explained by timing/network) vs log(O3) residuals from regressing it on the same controls (an added-variable plot).

---

## Part B: Diagnostic — is the 2026 drop F1-specific or Wikipedia-wide? (descriptive only)
The v1 report shows median race-weekend `views_norm` falling about 27% for the US **and about 29% for GB** from 2025 to 2026. Before modeling, check whether something global caused it.

For US, GB, CA, AU, IE, NZ, and also the median across all `is_donor_auto` countries:
1. **F1 attention:** median race-weekend `views_norm` for `f1_total` in 2025 vs 2026, with % change.
2. **Control content:** the same for `control_sport` and `control_motorsport`.
3. **Overall Wikipedia traffic:** total raw `views_en` from Mar 1 to Nov 28, 2025 vs the same dates in 2026, with % change.
4. **Normalization check:** % change in `f1_total` with **raw** views vs with normalized views.

Output one table plus `decline_2026.png` (grouped bars of % change by country and metric). Add a 3-line plain-English readout: is the decline F1-specific, sport-wide, or Wikipedia-wide, and is it similar in the US and the comparison countries? **No causal claims.**

---

## Report format (`reports/qa/proxy_v2.md`)
1. **Verdict box:** PASS / WEAK / FAIL for the primary spec, N, coefficient, p, ΔR², and whether it survives robustness.
2. Table: all outcomes × M0/M1/M2.
3. Robustness table.
4. Plots.
5. Part B table, chart, and readout.
6. **Notes:** races dropped and why; any data issue found.

Keep the report under about 2 pages of tables. No interpretation beyond the readout lines.
