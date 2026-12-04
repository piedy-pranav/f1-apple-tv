# Analysis B: Casual vs core fans, triple difference

## Question it answers
After F1 moved to Apple TV in 2026, did US attention to casual-fan Wikipedia pages (main F1 page, grand-prix pages, season pages, Drive to Survive, the F1 film) fall more than attention to core-fan pages (DRS, car, regulations, tyres, F1 Group), beyond the same gap in other countries? A drop in casual attention relative to core supports H3 ("casual fans left, core fans stayed").

## Headline result
**We found no sign that casual US fans left more than core fans.** In the headline version (US only, film page removed, V3-V2), casual pages did *better* than core pages in 2026: casual-vs-core views were +86% higher after the switch (95% CI +45% to +139%, 73 races), the opposite of H3. Core pages are too thin to read this as "core fans stayed": they sit near Wikimedia's 90-view publication cut-off, so their 2026 fall is probably overstated. The honest reading is that this test cannot confirm H3, and nothing in it suggests casual fans were lost.

## Key numbers
Percent = exp(b) − 1 on the key coefficient. Negative would support H3.

| Version | What it is | exp(b) − 1 (95% CI) | N rows used | Inference |
|---|---|---|---|---|
| V1 | Triple difference as specified: US × casual × post, US + 32 primary donors | **+206%** (−29% to +1,221%), p = 0.13 | 3,163 of 4,818 (11 effective countries) | Country placebo: only 2 usable placebos (MY, NO); US ranks 3 of 3, permutation p = 0.67 two-sided |
| V2 | US only, casual × post, race and group effects | **+71%** (+30% to +125%), p = 0.0001 | 146 (73 races) | SEs clustered by race. **Placebo in time** (fake switch at first 2025 race): +62% (+23% to +113%), p = 0.001, so it fails |
| V3-V1 | V1 with the film page removed | **+176%** (−36% to +1,086%), p = 0.17 | 3,163 | Same placebo set as V1: permutation p = 0.67 |
| **V3-V2 (headline)** | V2 with the film page removed | **+86%** (+45% to +139%), p < 0.0001 | 146 (73 races) | Placebo in time: +13% (−5% to +34%), p = 0.18, so it passes |

- **Event study vs 2023, V3-V2** (casual-vs-core gap): 2024 −1% (−22% to +25%), 2025 +12% (−8% to +36%), 2026 +96% (+47% to +162%). With the film page (V2): 2024 +4%, 2025 +67%, 2026 +131%. The 2023 reference is only 5 races (from 2023-09-24).
- **Coverage (problem 1).** Core pages have views on 0–4% of race weekends in all 32 primary donors and on 100% in the US. Only GB (88%) is high, and GB is not in the primary pool. CA 22%, AU 23%, IN 28%, NZ 5%.
- **Zero cells in V1.** pyfixest dropped 22 of 66 country-group cells for being all zeros (all 22 are core cells; 1,606 rows), plus 49 other separated rows (1,655 rows in total). Only the US and 10 donors have both groups. Only 2 of those donors (MY, NO) have core views both before and after the switch, so they carry the whole donor comparison.
- **Film page (problem 2).** The rebuild with the film page matched `panel_race_weekend` exactly for the US and donors (2,409 rows, 0 differences). The film was 34% of US casual weekend views in 2025 (16% in 2026, 6% in 2024), against 16% in the donors in 2025.
- **Offset.** Total English-Wikipedia views are the same for casual and core within a country-race, so the fixed effects absorb the offset. The V1 coefficient is identical with and without it (1.118).

## Figure to use in the report
`fig_B_event_study.png`: US casual-vs-core pageviews by season relative to 2023, with and without the film page, 95% intervals, and the 2026 switch marked. Caption: "Without the film page, casual and core US pages moved together through 2025 and then casual pulled ahead in 2026, the opposite of what 'casual fans left' predicts; core pages are near Wikimedia's publication cut-off, so read the size with caution."

## Robustness (one line per check: holds / doesn't hold)
"Holds" = same sign as the main estimate of that version.
- **`is_donor_auto` pool (V1, V3-V1): does not hold.** The sign flips to −20% (−43% to +14%, p = 0.22) for V1 and −24% (−46% to +7%, p = 0.12) for V3-V1. This pool adds GB, CA and AU, the only other countries with real core data. Neither is significant. The placebo test on this pool (AU, CA, GB, MY, NO) gives permutation p = 0.67, so it does not separate the US from chance either.
- **OLS on log(1 + views_norm): holds** for all four versions (V1 +170%, V2 +84%, V3-V1 +157%, V3-V2 +87%). The V1 figure is dominated by donor zeros.
- **`race_specific` vs `core`: holds** in sign for all four. V2 and V3-V2 are +126% (+58% to +224%, p < 0.001); V1 and V3-V1 are +106% but not significant (p = 0.26). This check is unaffected by the film page.
- **Excluding the US-hosted races: holds.** V2 +65%, V3-V2 +82% (both p ≤ 0.002); V1 +199% and V3-V1 +168% (not significant).
- **Placebo in time (V2): fails with the film page, passes without it.** The film page (released June 2025) creates a fake "break" at the start of 2025. This is why V3-V2 is the cleaner version.
- **Country placebo test (V1, V3-V1): cannot be run meaningfully.** 22 donors have no core views at all, and 8 more have core views only before the switch, so their Poisson fits diverge (coefficients around ±15) and are excluded.

## Caveats (max 3 bullets)
- **Core is measured near the cut-off.** Wikimedia publishes a page-day only at 90+ views. In the US, the share of core page-days published fell from 66% (2025) to 32% (2026), and 69% of the published 2026 core page-days are under 150 views. Part of the apparent core decline may be pages dropping below the cut-off, which would make casual look better than it was.
- **V1, the specified design, has almost no information.** Donor core series are nearly all zeros, so V1 rests on the US versus two donors with a single published core weekend each before and after. Its interval runs from −29% to +1,221%, and the placebo test has at most 3 ranks. V1 cannot confirm or reject H3.
- **Pool-dependent, single-switch design.** With one treated country the SEs rely on race clusters (V2) or on 11 effective countries (V1). The V1 sign flips when the pool includes GB, CA and AU. The 2023 reference season has only 5 races.

## Recommendation implication
Analysis B gives no evidence for "the paywall cost casual fans more than core fans", and it cannot show that core fans stayed. Do not use B as the headline for H3. Use A for the dose-response story, and cite B as a null with weak measurement of core fans.

## Appendix material (tables/figures that belong in the appendix)
- Table: share of race weekends with views above the publication threshold, casual vs core, by country (notebook section 2).
- Table: US casual views with and without the film page, by season (section 3), and the US page-day publication diagnostic.
- `tab_B.csv`: all estimates, checks, country placebos, permutation summaries and placebos in time, with row types.
- Event-study table for V2 and V3-V2, and the V1 / V3-V1 placebo coefficient tables.
