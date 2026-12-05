# Analysis D: India's 2024 price cut, the mirror image (synthetic difference-in-differences)

## Question it answers (1–2 sentences)
When watching F1 in India got much cheaper in 2024, did Indian F1 attention rise compared with a "synthetic India" built from comparison countries (H4: price works both ways)? In 2024 FanCode replaced F1 TV Pro as the only option, and the season price fell from INR 2,999 to INR 599, about −80%.

## Headline result (one sentence a manager understands, with the number)
We find no reliable evidence that the ~80% price cut raised Indian F1 attention. The main estimate is +8.5% (95% interval −20% to +48%), but the sign flips depending on the method or comparison set, and India was already drifting down relative to the comparison countries during 2023.

## Key numbers (estimate, CI or p-value, N)
- **Synthetic DiD ATT (2024–25 vs 2023):** +0.082 log points (+8.5%). Placebo SE 0.157, 95% CI [−0.226, +0.390], which is [−20%, +48%].
- **Placebo across countries:** India ranks 6 of 8 by absolute size. Two-sided permutation p = 0.75, one-sided p (India higher) = 0.375.
- **N:** India + 7 comparison countries (GR, HU, ID, MY, PH, PL, SG; country weights 0.12–0.17) × 67 races: **19 before (2023, short pre-period)** and 48 after (2024–2025). Canada 2023 and the last two 2023 races (Las Vegas, Abu Dhabi) are data-gap days.
- **The time weights pile onto one race:** 82% of the pre-period weight sits on Qatar 2023 (2023_17). The main estimate is effectively "2024–25 vs late 2023", which explains why it differs from plain DiD.
- **Other estimators:** plain DiD −24.3%. Augmented synthetic control (ridge, unit fixed effects) −17.1%.
- **Price sources:** F1 TV Pro India 2023 cost INR 2,999/season or INR 249/month ([Inc42, 16 Feb 2023](https://inc42.com/buzz/formula-1s-f1-tv-makes-silent-debut-in-india-ahead-of-the-2023-world-championship)). FanCode 2024 cost INR 599/season or INR 49 per race weekend ([Autocar India, 29 Feb 2024](https://autocarindia.com/motor-sports-news/fancode-to-stream-f1-in-india-packages-start-at-rs-49-430827)). Pranav should confirm from first-hand knowledge.

## Figure to use in the report (file name + one-sentence caption)
`fig_D_india.png`: "After India's ~80% F1 price cut in 2024, Indian F1 attention (blue) did not clearly pull away from a synthetic India (orange). Depending on method or comparison set, the estimates range from −24% to +17%."

## Robustness (one line per check: holds / doesn't hold)
"Holds" = same conclusion as the main result (no clear effect: 95% CI includes 0).
- **Check 1, gap flat before 2024:** DOES NOT HOLD. India sits well above its synthetic twin in early 2023 (gap up to +1.0) and at or below it by late 2023. The pre-period gap averages +0.36 (SD 0.43), so there is a pre-existing downward drift.
- **Check 2, placebo across countries:** HOLDS. India ranks 6 of 8 (p = 0.75).
- **Check 3, fake switch after the 2023 summer break:** DOES NOT HOLD. −0.76 (−53%), CI [−1.37, −0.15], on only 11 pre and 8 post races. That is a significant fake "effect", confirming the 2023 drift.
- **Check 4, placebo outcome (India non-F1 sports pages):** HOLDS. −0.06, CI [−1.42, +1.30] (only 3 comparison countries above threshold).
- **Check 5, raw views:** HOLDS, but the sign flips. −0.14 (−13%), CI [−0.34, +0.06].
- **Check 6, drop one comparison country at a time:** HOLDS (no significant result), but the sign flips. Range −0.14 (drop HU) to +0.16 (drop MY).
- **Check 7, drop US-hosted races:** HOLDS. +0.05 (+5%), CI [−0.29, +0.39].
- **Sensitivity, `f1_total_norm` (all F1 pages, 26 donors):** HOLDS, borderline. +0.46 (+59%), CI [−0.08, +1.00]. Broader F1 interest (drivers, teams) may have grown even though race-article attention didn't.
- **Sensitivity, `is_donor_auto` pool (16 donors):** HOLDS, sign flips. −0.13 (−12.5%), CI [−0.35, +0.08].
- **Sensitivity, all 32 donors with log(1 + O3_norm):** HOLDS. +0.05, CI [−2.10, +2.21].
- **Sensitivity, 2024 only (first FanCode season):** HOLDS, sign flips. −0.24 (−21%), CI [−0.57, +0.10].
- **Sensitivity, drop 2023 races before Wikimedia's bot-filter change (2023-05-25):** HOLDS. +0.08 (+8.5%), CI [−0.21, +0.38].

## Caveats (max 3 bullets)
- **Short, drifting pre-period.** There are only 19 usable 2023 races, and India's attention fell relative to the comparison countries during 2023 (checks 1 and 3 fail). The comparison countries can't credibly stand in for "India without the price cut", so treat every number here as descriptive.
- **India's 2023 rows sit outside the standard model window** (`in_model_window = False`, D6). They are used here by agreed exception, still with `has_gap == False`. Pranav should confirm these rows are fit for a pre-period (or add a D-specific flag). Early-2023 rows also predate Wikimedia's stricter bot filter. Dropping them doesn't change the estimate, but it shortens the pre-period to 14 races.
- **The race-article outcome and the all-F1-pages outcome disagree** (+8.5% vs +59%), so a broader-interest gain can't be ruled out. The comparison pool is again the 7 countries above threshold in every race.

## Recommendation implication (1–2 sentences)
India gives no clean evidence that cutting price wins attention back, so the report shouldn't rest the free-race or reach-first argument on it. At most it's suggestive (the all-F1-pages measure rose), and it belongs in the report as a caveated bonus, not a finding.

## Appendix material (tables/figures that belong in the appendix)
- `tab_D.csv`: every estimate (main, cross-checks, checks 2–7, leave-one-out rows, sensitivities) with SE, CI, donor count and pre/post race counts.
- The middle panel of `fig_D_india.png` (gap by race) shows the 2023 drift behind the failed pre-trend checks.
- Price comparison table: F1 TV Pro 2023 (INR 2,999/season) vs FanCode 2024 (INR 599/season, INR 49/race), with the two sources above.
