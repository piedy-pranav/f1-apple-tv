# Data decisions log: f1-apple-tv

Each decision gets an entry here. Rows in the manual files that are affected or checked carry `RESOLVED: <short message>` in their `notes`.
Source of truth for manual data: `data/reference/f1_manual_files.xlsx`. The three `*_manual.csv` files are generated from it (see D9).

| # | Date | Decision | Applies to | Why / modeling implication |
|---|---|---|---|---|
| D1 | 2026-12-01 | **US viewership uses the race-only average audience.** If a source gives only the full-telecast average, keep that figure, label it in `measurement`, and flag it. | `viewership_us_manual` (`avg_viewers`) | Sources mix race-only and full-telecast averages (e.g. Belgium 2025: 1.4M race-only vs ~1.08M full telecast after the rain delay). |
| D2 | 2026-12-01 | **Nielsen changed its method in 2025.** Late-2025 figures say "Nielsen Big Data + Panel" (Azerbaijan, US GP, Las Vegas, Qatar, Abu Dhabi). Add the derived flag `is_big_data_panel`. The proxy validation and any model using viewership must show results with and without these races, or include a dummy. | Viewership, QA, modeling | The new method may inflate audiences relative to earlier races. |
| D3 | 2026-12-01 | **The 2026 Tubi altcast races were free to watch live.** This was checked against articles. | `race_exceptions_manual`: 2026 R4 Miami, R18 Austin, R21 Las Vegas | Earlier drafts coded Miami and Austin `false`. |
| D4 | 2026-12-01 | **`us_free_to_watch = true` means a free way to watch the live race existed in the US**: the Apple TV app, Tubi, ABC broadcast TV, or Univision. `us_tubi_altcast` stays as its own flag. | `race_exceptions_manual` | Lets the team compare three tiers: free main feed vs free altcast only vs paywalled. |
| D5 | 2026-12-01 | **Keep the ABC races from 2023–25** (5 per season, `us_free_to_watch=true`). | `race_exceptions_manual` | They give a free-vs-cable comparison before the switch. They are also where the 2026 drops should be largest (e.g. Miami and Monaco: ABC in 2025, paywalled in 2026). |
| D6 | 2026-12-01 | **India is kept from 2024 only.** India's 2023 rows stay in the data for documentation, but modeling uses IN data from 2024-01-01 on. **Modeling note:** India's broadcaster changed in 2024 from F1 TV Pro only to FanCode, which made watching much cheaper. So India is *not* an untreated control around 2024. It is a **reverse treatment** (price drop) and could be studied separately (e.g. a 2023 vs 2024 event study for IN) as a mirror image of the US price rise. Don't use India as a synthetic-control donor for any window that spans 2023–2024. | `treatment_manual`, donor pool, modeling | Pranav's first-hand knowledge: FanCode made races much cheaper to watch in India. |
| D7 | 2026-12-01 | **Treatment conflicts resolved.** CA 2026 `fta_races=1` (Canadian GP on CTV only). NZ 2023/2024: Sky Sport NZ was the broadcaster and F1 TV Pro was available. | `treatment_manual` | The NZ resolution relies on Reddit threads, a weak source. It doesn't affect the core design because NZ is a minor donor. |
| D8 | 2026-12-01 | **WEAK_SOURCE viewership rows are excluded from the CSV** (2024 R5 China, 2024 R13 Hungary, 2025 R4 Bahrain). The 2024 R16 Italy CONFLICT row is **kept at 1.1M** with `review_status` noted; check whether dropping it changes the proxy-validation result. | `viewership_us_manual` | The proxy validation runs on 52–53 races. Report N in the paper. |
| D9 | 2026-12-01 | **The manual xlsx is the source of truth.** `src/import_manual.py` writes the three CSVs. It drops the review columns and the excluded rows, and normalizes types. Never edit the CSVs by hand. | `data/reference/` | Keeps one place to edit and one audit trail. |

## Open items
- **Italy 2024 (CONFLICT):** keep 1.1M (current) or exclude. Decide after seeing whether it changes the validation result.
- **The `measurement` column is free text.** Modeling should use only the derived `is_big_data_panel` flag.
