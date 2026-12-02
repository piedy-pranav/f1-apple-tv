# Analysis A: Within-US dose-response by access level

## Question it answers
Compared with the same race in 2025, and net of how comparison countries changed on that race, did US F1 attention fall more at 2026 races that lost more access (ABC free-to-air → paywall) than at races that moved from cable to the paywall?

## Headline result
Weak evidence at best: the two ABC→paywall races (Monaco, Mexico) changed -0.40 log points (-33%) relative to cable→paywall races (permutation p = 0.099 one-sided, 0.207 two-sided), but there is no graded pattern across access levels (trend slope +0.072 per step, p = 0.218); the ABC→free-altcast races, which also lost ABC, averaged +0.32, the highest of any group.

## Key numbers
- **Races used:** 18 of 21 matched 2026↔2025 pairs (outcome `log O3_norm`, benchmark = `is_donor_primary`, matched positives: 10–24 donors per pair). Dropped: interlagos (2026_20): US data gap: window files not usable (2026-11-08:empty); losail (2026_22): US data gap: window files not usable (2026-11-29:missing, 2026-11-30:missing); yas_marina (2026_23): race not yet run when data were pulled (2026-11-29); race date 2026-12-06; window files 2026-12-04:missing, 2026-12-05:missing, 2026-12-06:missing, 2026-12-07:missing; bahrain (2026_C1): cancelled, never held; jeddah (2026_C2): cancelled, never held; madring (2026_14): no 2025 race at this circuit (new venue), so no twin; sepang (2026_16): no 2025 race at this circuit (new venue), so no twin.
- **Mean D_r by transition** (log points, % ≈ exp−1; D_r < 0 = US fell more than comparison countries): ABC → paywall -0.27 (-24%, n=2); ABC → paid simulcast +0.09 (+10%, n=1); ABC → free altcast +0.32 (+38%, n=2); Cable → paywall +0.13 (+14%, n=11); Cable → free main feed +0.03 (+3%, n=2).
- **Gap (i), ABC→paywall minus Cable→paywall:** -0.403 log points (-33%); permutation p = 0.099 one-sided, 0.207 two-sided (10,000 permutations, seed 431; only 2 ABC→paywall races, so p is coarse). HC1 cross-check (anti-conservative with only 2 races in the group, so the permutation p is the one to quote): SE 0.170, p = 0.017.
- **Monotone trend (ii)** (table order, 1 = most access lost): slope +0.072 log points per step, Spearman rho +0.19; permutation p = 0.218 one-sided, 0.420 two-sided.
- **Placebo 2024→2025:** ABC→ABC minus cable→cable = -0.064 log points (-6%), two-sided permutation p = 0.703, N = 24 pairs (5 ABC, 19 cable).
- Race-to-race noise is large: single-race D_r values span -0.45 to +0.86; the 11 cable→paywall races alone range -0.45 to +0.80.

## Figure to use in the report
`fig_A_dose_response.png`: each dot is a 2026 race's US change relative to comparison countries, grouped by how much access it lost, with group means and 95% intervals. Caption: "Weak evidence only: Monaco and Mexico fell more than
cable races, but no graded pattern across access levels."

## Robustness (one line per check: holds / doesn't hold)
- **Check 1, placebo 2024→2025:** HOLDS (ABC→ABC minus cable→cable = -0.06 log points (-6%); two-sided permutation p = 0.703; n=24 pairs)
- **Check 2, is_donor_auto benchmark:** HOLDS (gap -0.45, one-sided p 0.052; trend +0.062, p 0.254; n=18 races)
- **Check 3, raw views (O3_raw):** DOES NOT HOLD (gap -0.35, one-sided p 0.173; trend +0.036, p 0.390; n=18 races) - verdict differs from main (weaker than main)
- **Check 4, f1_total_norm:** DOES NOT HOLD (gap -0.73, one-sided p 0.019; trend +0.215, p 0.007; n=18 races) - verdict differs from main (clearer than main)
- **Check 5, drop the 3 US-hosted races:** HOLDS (gap -0.40, one-sided p 0.074; trend +0.087, p 0.179; n=15 races)
- **Extra, fixed donor set (<10% zero races):** HOLDS (gap -0.52, one-sided p 0.029; trend +0.102, p 0.126; n=18 races)
- **Sensitivity, alternative trend ordering:** trend +0.088, one-sided p 0.182 (main ordering +0.072, p 0.218)
- Check 4 "does not hold" because it is stronger, not weaker, than the main result. "Holds" means same direction as the main result for gap and trend and the same clear / not-clear verdict at one-sided p < 0.10.

## Caveats (max 3 bullets)
- **Very few races per group:** 2 ABC→paywall, 1 ABC→paid simulcast, 2 ABC→free altcast, 2 cable→free main feed vs 11 cable→paywall. Group intervals are wide and the gap p-value is coarse; the ranking of individual races is the evidence.
- **The benchmark only uses comparison countries above Wikimedia's release threshold in both years** (about 10–24 of 32 per pair; 0 means "below threshold", not zero readers), so it leans toward larger-readership countries; the fixed-donor-set check addresses this only partly. Brazil, Qatar and Abu Dhabi 2026 are excluded for missing US data and may change at the data freeze.
- **The reference group is itself positive** (cable→paywall races averaged +0.13: the US held up better than the comparison countries on most races, consistent with D11), so the ABC gap is relative to that. **The trend ordering is a judgment call** (the plan does not fix the order of ABC→free altcast vs cable→paywall), and race-specific shocks (e.g. Miami/Austin hosting in the US, home-driver effects) are only partly netted out by the benchmark.

## Recommendation implication
The ABC→paywall gap is suggestive but rests on two races and the ranking across access levels is not graded, so treat the free-race argument as unproven and lean on analyses B and C.

## Appendix material (tables/figures that belong in the appendix)
- `fig_A_placebo.png` (2024→2025 placebo) and the checks table (`tab_A.csv`, spec column), including the fixed-donor and alternative-ordering rows.
- `tab_A_races.csv` (every race's D_r, every spec) and `tab_A_donors.csv` (donor counts per pair, both benchmark versions).
