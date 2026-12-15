# Did Apple's F1 paywall cost Formula 1 its US fans?

UCLA Anderson MSBA · MGMTMSA-431 Internet Customer Analytics · Final project, December 2026
**Team:** Pranav Piedy (data pipeline), Yash Khadilkar (analyses A, B), Forum Sanjanwala (analyses C, D), Kenneth Petrowsky (report)

**The report:** [`docs/Internet Customer Analytics Project - Final Report.pdf`](docs/Internet%20Customer%20Analytics%20Project%20-%20Final%20Report.pdf)

This repository holds everything behind that report: the pipeline that collects and checks the data, the hand-verified viewership data, the four analysis notebooks and their outputs. This README is the map.

---

## 1. Project overview

**The business change.** In 2026, Formula 1's US media rights moved from ESPN/ABC (cable, plus about 5 free ABC races a year) to an **exclusive Apple TV subscription**. Apple pays about $140M a year against ESPN's ~$85M, but publishes no audience numbers. Public evidence conflicts: Apple and F1 say viewing is up, while Samba TV smart-TV data shows household reach down 66–68% at marquee races.

**The question (customer acquisition and retention).** Did putting races behind a paywall reduce US fan attention, and which fans did it lose (casual vs core)? Liberty Media faces this trade-off between reach and rights fees when the Apple deal ends after 2030.

**Our approach.** Apple's numbers are private, so we measure **fan attention** with daily **Wikipedia pageviews by country**. Wikimedia publishes this dataset with differential privacy, and we validated it against Nielsen TV audiences that we collected by hand. We then test four hypotheses with quasi-experimental designs from the course (difference-in-differences and synthetic control):

| # | Hypothesis | Analysis |
|---|---|---|
| H1 | US attention fell in 2026 relative to comparable countries where nothing changed | C: synthetic DiD, US vs a synthetic US |
| H2 | Races that lost more access (free ABC → paywall) fell more than races that lost cable | A: race-by-race DiD (dose-response) |
| H3 | Casual fans left while core fans stayed | B: casual vs core page DiD within the US |
| H4 | Price works both ways: India's ~80% price cut in 2024 should have raised attention | D: synthetic DiD, India vs a synthetic India |

---

## 2. Data collection

No ready-made dataset answers this question, so we built one. Every step is scripted in `src/` and run through the `Makefile`. Every judgment call is logged in [`docs/DECISIONS.md`](docs/DECISIONS.md) (D1–D18).

### 2.1 Sources

| Source | What we use | How |
|---|---|---|
| Wikimedia differential-privacy pageviews | Daily views by country × article, Feb 2023 – Nov 2026 | `src/pull_pageviews.py` streams ~1,400 daily files (**32 GB, 503 million rows**) and keeps 636,000 rows for 223 articles |
| Jolpica-F1 API | Calendar, results, drivers' nationalities, Wikipedia links | `src/build_races.py`, `src/build_articles.py`, `src/build_home_drivers.py` |
| OpenF1 API | Session start times, cancellations | `src/build_races.py` |
| Wikipedia / Wikidata API | Stable page IDs for each article (joins use `page_id`; Wikidata item IDs are wrong in some source rows) | `src/build_articles.py` |
| **Press releases and trade reports (by hand)** | US Nielsen audience per race; US broadcaster and free viewing options per race; main broadcaster by country and season | `data/reference/f1_manual_files.xlsx` → `src/import_manual.py` |

### 2.2 Manual data and how it was verified

Apple publishes no audience figures, so the US Nielsen audiences for 2023–2025 were **compiled by hand for 56 races**. Every row stores its source URL (49 distinct sources) and carries a `review_status` from checking the figure against the full source page:
- **52 rows** are `VERIFIED_FULL_PAGE` and kept.
- **3 rows** are `WEAK_SOURCE` and dropped (D8).
- **1 row** (Italy 2024) is `EXCLUDED` because its sources conflict (D8).

The broadcaster file (28 rows, 7 countries × 4 seasons) and the race-exceptions file (20 rows: free ABC races, Tubi altcasts, Apple-free races) went through the same review.

The workbook is the single source of truth (D9). `make manual` validates row counts and race IDs, then writes the three CSVs. The CSVs are never edited by hand.

### 2.3 Data-quality checks (`make qa` → `reports/qa/qa_report.md`)

All data checks pass. The report's last line, "Proxy validation: WARN", is the superseded v1 test explained in §2.4.
- **Regression values:** 6 of 6 reference values from the raw files are reproduced exactly.
- **Download completeness:** the manifest has one row per day (1,401 days), with 0 download errors and every non-ok day explained.
- **Wikimedia method change:** no backfilled US rows before the US series starts (2023-09-20).
- **Known problem days:** all 9 are flagged (`has_gap`) and excluded from models.
- **Race windows:** every race has a complete weekend window, and baseline windows contain no other race weekend.
- **Comparison countries:** every donor country passes the coverage rule.

### 2.4 Pre-modeling checks: is pageview attention a valid stand-in for viewing? (`make proxy2` → `reports/qa/proxy_v2.md`)

Before any causal model, we tested whether pageviews track TV audiences. This is where the **attention factor** comes from.

1. **First attempt (v1) failed.** The raw correlation between US pageviews and Nielsen viewers was only 0.35 (threshold 0.5). Race timing drives both, so we redesigned the test rather than proceed.
2. **Five candidate attention measures (O1–O5)** were defined: all F1 pages over the weekend, the race article alone, the race article plus the main Formula One article, and race-day-only and day-after-only versions.
3. **The decision rule was fixed in advance:** PASS = coefficient > 0, p < 0.05 and ΔR² ≥ 0.05 over a controls-only model. Each measure was regressed (OLS, HC1 SEs, N = 51 races) controlling for start time, sprint weekend, network, season, Nielsen's 2025 method change and US-hosted races.
4. **Result: PASS.** The primary measure O3 (race article + Formula One article, race day + day after, per 1M English-Wikipedia views) has **coefficient 0.455** (SE 0.115, p < 0.001, ΔR² 0.090, partial r 0.53). **10% more attention ≈ 4.5% more viewers.** This 0.45 is the attention factor used to turn attention effects into rough viewer effects.
5. **Five robustness checks all pass:** ESPN cable races only, without Nielsen "Big Data" races, without Italy 2024, without the 3 most influential races, and on raw pageviews.

A sixth, descriptive check showed that **F1 attention fell in every country in 2026** (US −27%, median comparison country −32%), while US non-F1 sports pages rose. A naive before/after comparison would therefore blame Apple for a global slump. This shaped every design below (D11).

**Comparison pool.** `is_donor_primary` covers 32 countries with no home driver in 2025–26, since home-driver hype distorts baselines. India is left out because its own price changed in 2024 (D6).

---

## 3. Models and causal-inference methods

All four analyses use quasi-experimental designs from the course: **difference-in-differences (DiD)** and **synthetic control**. Each notebook starts with a markdown cell that records any agreed change to the specification. Seed 431 is used for all randomness.

| Analysis | Notebook | Design | Inference |
|---|---|---|---|
| **A. Races that lost more access** (H2) | [`notebooks/A_yash.ipynb`](notebooks/A_yash.ipynb) | Race-by-race DiD: each 2026 race vs the same circuit in 2025, net of the comparison countries' change. The races are then compared across five access transitions (ABC → paywall, cable → paywall, …). 18 race pairs. | Permutation test (10,000 shuffles); 2024→25 placebo |
| **B. Casual vs core fans** (H3) | [`notebooks/B_yash.ipynb`](notebooks/B_yash.ipynb) | Poisson DiD (`pyfixest`): US casual pages vs core pages, before vs after the switch, with race and page-group effects. The cross-country triple difference is also reported. | Race-clustered SEs, placebo in time, country placebo test |
| **C. US vs a synthetic US** (H1) | [`notebooks/C_forum.ipynb`](notebooks/C_forum.ipynb) | **Synthetic difference-in-differences** (Arkhangelsky et al. 2021): a weighted blend of comparison countries that tracked the US over 53 pre-switch races, compared over 20 post-switch races. | Placebo SE, placebo-across-countries ranking, fake switch in 2025 |
| **D. India's price cut** (H4) | [`notebooks/D_forum.ipynb`](notebooks/D_forum.ipynb) | Same synthetic DiD, with India as the treated country (2023 pre, 2024–25 post) | As C |

**Why synthetic DiD.** No single country looks like the US, so a weighted synthetic US is needed. The US also sits *below* every comparison country in level, which plain synthetic control cannot match. Synthetic DiD adds DiD's level adjustment. With one treated country, ordinary SEs are unreliable, so every result is judged with placebo and permutation tests.

**Implementation notes.**
- [`notebooks/sdid_tools.py`](notebooks/sdid_tools.py) is a numpy port of the R `synthdid` algorithm, because the Python `synthdid` package crashes on current pandas. It matches the package to 5 decimals (validation table in C §3; D17).
- Augmented synthetic control (`pysyncon`) is a cross-check.
- Zero pageview counts mean "below Wikimedia's publication threshold", not zero readers, and are never imputed. Instead, comparison countries are restricted to those with positive values (D16).

**Robustness for every analysis:**
- raw vs normalized views
- a broader all-F1-pages measure
- a wider comparison pool (`is_donor_auto`)
- dropping the US-hosted races
- a fake switch date
- leave-one-country-out (C, D)

Each analysis writes its figures, tables and a plain-English summary to `outputs/<A|B|C|D>/`, ending in `summary_<X>.md`.

---

## 4. Results

**Headline: the switch to Apple TV did not measurably reduce US fan attention beyond the worldwide 2026 slump.** Losses as large as Samba TV's 66–68% are very unlikely, but a moderate loss cannot be ruled out.

| Analysis | Estimate | Reading | Details |
|---|---|---|---|
| C. US vs synthetic US | **+2.5%** (95% CI −52% to +121%). The US ranks 8 of 8 in the placebo test (p = 1.00). | No US-specific loss. In viewers (× 0.455): −28% to +43%. Samba's −66% would need about a −90% attention drop. | [`outputs/C/summary_C.md`](outputs/C/summary_C.md) |
| A. Races that lost more access | ABC → paywall vs cable → paywall: **−33%** (one-sided permutation p = 0.10, 2 races). No graded trend (p = 0.22). 2024→25 placebo −6% (p = 0.70). | A weak hint that losing *free* TV hurts, resting on Monaco and Mexico | [`outputs/A/summary_A.md`](outputs/A/summary_A.md) |
| B. Casual vs core | Casual vs core after the switch: **+86%** (95% CI +45% to +139%). Fake-switch placebo +13% (p = 0.18). | The opposite of "casual fans left". Core pages sit near the publication threshold, so their fall is overstated. | [`outputs/B/summary_B.md`](outputs/B/summary_B.md) |
| D. India price cut | **+8.5%** (95% CI −20% to +48%). The sign flips across methods. | No reliable evidence that the price cut raised attention. India was already drifting before the cut. | [`outputs/D/summary_D.md`](outputs/D/summary_D.md) |

**Recommendation (from the report).** Keep the streaming model at the 2030 renewal. Negotiate a set of free races, run as a controlled test of fan acquisition, and require Apple to share audience data.

---

## 5. Caveats

- **Attention is a proxy.** It is validated against Nielsen within seasons (§2.4), but it measures attention, not subscriptions or cancellations.
- **Our attention result may understate a loss in viewing.** Cadillac's 2026 debut may have lifted US interest at the same time as the switch. Some fans may also read about races instead of watching them, which would keep attention up while viewing falls.
- **Low power.** There is one treated country and one post-switch season, and only 7 comparison countries clear Wikimedia's threshold in every race (C, D). Race-to-race noise is about 30%. The designs rule out *large* losses, not moderate ones. This is a well-explored null, not proof of no effect.
- **Comparison countries lean toward Asia and Eastern Europe** (GR, HU, ID, MY, PH, PL, SG), because they are the ones with complete data.
- **Few races per access group in A.** Two ABC → paywall races, so the p-values are coarse.
- **Core pages are thin in B.** They are almost never published outside the US, so the cross-country version has little information. The headline B result is US-only, with the F1 film page removed (D18).
- **India's pre-period (D) is short and drifting.** There are only 19 usable 2023 races, and the pre-trend checks fail. Treat D as descriptive.
- **Data cut-off.** The data was pulled on 2026-11-29 (tag `v1.0-data`). Brazil, Qatar and Abu Dhabi 2026 are excluded, because of US data gaps or because the race had not yet been run (D13).
- **Nielsen changed its method in late 2025.** The proxy check controls for it and is robust without those races (D2).

---

## 6. Running it locally

Requires **Python ≥ 3.11** and git. Tested on macOS with Python 3.12.

```bash
git clone https://github.com/piedy-pranav/f1-apple-tv.git
cd f1-apple-tv
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Option 1: re-run the analyses (no download needed).** The processed data is in the repo (`data/processed/`, ~10 MB).

```bash
jupyter lab notebooks/      # open A_yash, B_yash, C_forum, D_forum and run all cells
# or headless:
jupyter nbconvert --to notebook --execute --output A_run.ipynb notebooks/A_yash.ipynb
```

Each notebook loads only `data/processed/` and `data/reference/`, and writes to `outputs/<X>/`.

**Option 2: re-run the data checks and modeling inputs from the committed data (about 30 seconds).**

```bash
make modeling_inputs qa proxy2
```

This rebuilds the panels and modeling inputs, re-runs every data-quality check (`reports/qa/qa_report.md`) and re-runs the proxy validation (`reports/qa/proxy_v2.md`). It needs internet access for one small API call (drivers' nationalities). The rebuilt files match the committed ones exactly.

**Option 3: full rebuild from raw sources.**

```bash
make all
```

This re-downloads and filters about 30 GB of Wikimedia files day by day, which takes several hours. It caches API responses in `data/cache/`. Raw files are streamed and never stored, so nothing large is kept on disk. Run `make help` to list every step.

### Repository map

```
f1-apple-tv/
├── README.md                 ← you are here
├── Makefile, config.yaml     pipeline commands and settings (dates, windows, article groups)
├── src/                      data pipeline (pull, build, import, QA, proxy validation)
├── data/
│   ├── reference/            lookup tables + hand-verified manual data
│   │   ├── f1_manual_files.xlsx       source of truth for the manual data (with review status)
│   │   ├── viewership_us_manual.csv   US Nielsen audience per race (52 rows, source URL on each)
│   │   ├── treatment_manual.csv       broadcaster × country × season
│   │   ├── race_exceptions_manual.csv free / simulcast / Tubi races
│   │   └── articles.csv, races.csv, home_drivers.csv, race_controls.csv
│   └── processed/            analysis-ready panels (country × race, country × race × page group, daily)
├── notebooks/                A_yash, B_yash, C_forum, D_forum (+ sdid_tools.py)
├── outputs/A … D/            figures, tables, summary_<X>.md per analysis
├── reports/qa/               qa_report.md, proxy_v2.md and plots
└── docs/
    ├── Internet Customer Analytics Project - Final Report.pdf
    ├── DECISIONS.md          every data and modeling decision (D1–D18) and why
    ├── MODELING_PLAN.md      hypotheses and the pre-specified model specs
    ├── data_dictionary.md    every column of every file
    └── data_quality_log.md   known gaps and issues
```

Other files: `SPEC.md` (how the pipeline was built), `CLAUDE.md` (instructions for the AI coding assistant used by the team), and `docs/NEXT_STEPS.md`, `PROXY_V2.md`, `DATA_PREP_TASK.md` (internal task notes).
