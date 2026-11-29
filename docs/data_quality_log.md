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
