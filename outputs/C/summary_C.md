# Analysis C: US vs a synthetic US (cross-country synthetic difference-in-differences)

## Question it answers (1–2 sentences)
How much lower was total US F1 attention in 2026 than it would have been without the Apple TV paywall (H1)? We compare the actual US with a "synthetic US": a weighted blend of comparison countries that tracked US race-weekend attention over the 53 races before 2026.

## Headline result (one sentence a manager understands, with the number)
US F1 attention in 2026 was about where a synthetic US says it would have been without the paywall (+2.5%, 95% interval −52% to +121%), so this design finds no US-specific loss. It is too noisy to rule out a moderate one.

## Key numbers (estimate, CI or p-value, N)
- **Synthetic DiD ATT:** +0.024 log points (+2.5%). Placebo SE 0.392, 95% CI [−0.744, +0.793], which is [−52%, +121%].
- **Placebo across countries:** the US effect is the *smallest* of 8 in absolute size (rank 8 of 8). Two-sided permutation p = 1.00, one-sided p (US more negative) = 0.375. With 7 comparison countries the smallest possible p is 0.125.
- **N:** US + 7 comparison countries (GR, HU, ID, MY, PH, PL, SG) × 73 races: 53 before the switch (2023-09-24 to 2025-12-07) and 20 in 2026. Brazil, Qatar and Abu Dhabi 2026 are excluded (US data gaps or not yet run).
- **Comparison countries:** `is_donor_primary` restricted to countries above Wikimedia's release threshold in every race (agreed rule). 25 of 32 have at least one 0 race and drop out. Weights are fairly even: PH 0.16, PL 0.16, MY 0.15, ID 0.15, HU 0.15, GR 0.12, SG 0.11.
- **Other estimators:** plain DiD +5.4%. Augmented synthetic control (ridge, unit fixed effects) −7.0%. Plain synthetic control (no level shift) can't fit: the US sits below every comparison country (pre-period RMSE 1.96 log points), so its −88% is meaningless.
- **Pre-period fit:** the US-minus-synthetic gap before 2026 averages −0.02 with a race-to-race SD of 0.29 log points. The 2026 average gap (+0.02) is 0.08 of that SD.
- **What the CI rules out:** losses larger than about 52% of attention. That is smaller than Samba TV's −66% to −68% household claims, but attention ≠ viewers (see D12 for the conversion).

## Figure to use in the report (file name + one-sentence caption)
`fig_C_synth.png`: "US F1 attention (blue) tracked a weighted blend of comparison countries (orange) before 2026 and stayed on it after the switch to Apple TV. The 2026 gap averages +2%, inside normal race-to-race noise."

## Robustness (one line per check: holds / doesn't hold)
"Holds" = same conclusion as the main result (no clear US-specific loss: 95% CI includes 0, or the point estimate isn't negative).
- **Check 1, gap flat before 2026:** HOLDS. Pre-2026 gap mean −0.02 (SD 0.29), no trend visible, but race-to-race noise is large.
- **Check 2, placebo across countries:** HOLDS. The US ranks 8 of 8 (p = 1.00). With the larger `is_donor_auto` positive pool (14 placebos), p = 0.93.
- **Check 3, fake switch at the start of 2025:** HOLDS. −0.19 (−17%), CI [−0.81, +0.43], so there's no spurious effect. The size is a reminder of how noisy single-season comparisons are.
- **Check 4, placebo outcome (US non-F1 sports pages):** DOES NOT HOLD. +0.65 (+92%), CI [+0.12, +1.18], but only 3 comparison countries (ID, MY, PH) are above threshold for these pages. US sports pages rose against them in 2026 (consistent with the +8% in D11). So that 3-country control is poor for this outcome. It isn't evidence for a paywall effect on F1.
- **Check 5, raw views (not normalized):** HOLDS. +0.23 (+26%), CI [−0.42, +0.89]. Higher than normalized, as expected, since overall US Wikipedia traffic fell (D11).
- **Check 6, drop one comparison country at a time:** HOLDS. Range −0.06 (drop ID) to +0.16 (drop PL), with no single country driving the result.
- **Check 7, drop US-hosted races:** HOLDS. +0.003 (+0.3%), CI [−0.95, +0.95].
- **Sensitivity, `f1_total_norm` (26 donors):** HOLDS. −0.025 (−2.4%), CI [−0.54, +0.49].
- **Sensitivity, `is_donor_auto` pool (14 always-positive donors, incl. GB, AU, CA):** HOLDS. +0.086 (+9.0%), CI [−0.86, +1.03].
- **Sensitivity, all 32 primary donors with log(1 + O3_norm):** HOLDS. +0.11 (+11%), CI [−2.27, +2.49] (very noisy).
- **Cross-check, augmented synthetic control:** HOLDS. −0.07 (−7%).

## Caveats (max 3 bullets)
- **Low power:** only 7 comparison countries clear Wikimedia's threshold in every race, and race-to-race noise is ~0.29 log points. The design can detect only very large effects (the CI spans −52% to +121%). "No effect found" is not "no effect".
- **The comparison pool is small and mostly Asian/Eastern European** (PH, PL, MY, SG, HU, ID, GR), chosen for being above threshold. It leans toward larger-readership countries, and the placebo-outcome check shows this pool doesn't match US non-F1 sports pages well.
- **The 2026 slump was global** (D11), so this is the design most exposed to comparison-country choice. Analyses A and B, which compare within the US, carry the headline.

## Recommendation implication (1–2 sentences)
At the level of total US attention, there's no sign the Apple TV exclusive cost F1 more than the global 2026 slump did, and very large losses like Samba's −66% are unlikely. This supports a "no measurable US-specific loss" reading. Liberty should lean on A and B for whether particular fans (casual, free-race viewers) were lost.

## Appendix material (tables/figures that belong in the appendix)
- `fig_C_placebos.png`: US gap against each comparison country's placebo gap, plus a forest plot of every check.
- `tab_C.csv`: every estimate (main, cross-checks, checks 2–7, leave-one-out rows, sensitivities) with SE, CI, donor count and pre/post race counts.
- Method note: synthetic DiD implemented as a numpy port of the R `synthdid` algorithm (`notebooks/sdid_tools.py`). It matches the Python `synthdid` package to 5 decimals (validation table in `notebooks/C_forum.ipynb` §3). The package itself doesn't run on the repo's pandas version.
