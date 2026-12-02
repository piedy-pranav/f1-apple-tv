# f1-apple-tv

**Did Apple's F1 paywall cost Formula 1 its US fans?**
UCLA Anderson MSBA · MGMTMSA-431 Internet Customer Analytics · Final project · Due **Dec 15, 2026**

---

## The project in 30 seconds

- **What changed:** in 2026, F1's US TV rights moved from ESPN/ABC (cable plus 5 free ABC races a year) to an **exclusive Apple TV subscription**. Apple publishes no audience numbers.
- **Our question:** did the paywall reduce US fan attention, which fans did it lose (casual vs core), and what does that mean for Liberty Media's 2030 renewal?
- **How we measure attention:** daily **Wikipedia pageviews by country** (Wikimedia's privacy-protected dataset). We checked them against Nielsen TV audiences for 51 races: once race timing is held fixed, **10% more attention ≈ 4.5% more viewers** (proxy validation **PASS**).
- **The catch we found:** F1 attention fell **everywhere** in 2026, and more in other countries than in the US. So the headline analyses compare races and fan types *within* the US (see `docs/MODELING_PLAN.md`).

---

## Team and roles

| Who | Role | Works in |
|---|---|---|
| **Pranav** | Data: extraction, cleaning, loading; owns the pipeline and all data decisions | `src/`, `data/`, `docs/DECISIONS.md` |
| **Yash** | Modeling: A (within-US dose-response), B (casual vs core) | `notebooks/A_*`, `notebooks/B_*`, `outputs/A`, `outputs/B` |
| **Forum** | Modeling: C (cross-country synthetic DiD), D (India price cut) | `notebooks/C_*`, `notebooks/D_*`, `outputs/C`, `outputs/D` |
| **Ken** | Report: ≤8-page executive summary (Question, Hypothesis, Method, Findings, Recommendation) + ≤3-page appendix | Reads `outputs/*/summary_*.md` |

Yash and Forum may rebalance A–D between them. **The handoff to Ken is the `summary_<X>.md` file** at the end of each analysis (template in `docs/MODELING_PLAN.md` §6).

---

## Start here

1. **Read, in order:** this README → `docs/DECISIONS.md` (every data decision, D1–D12) → `docs/MODELING_PLAN.md` (your analysis, exact specs, outputs).
2. **Clone and set up.** The processed data is already in the repo; you don't need to rebuild anything.

```bash
git clone https://github.com/piedy-pranav/f1-apple-tv.git
cd f1-apple-tv
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

3. **Load the data:**

```python
import pandas as pd
outcomes = pd.read_parquet("data/processed/panel_race_outcomes.parquet")  # country × race (A, C, D)
weekend  = pd.read_parquet("data/processed/panel_race_weekend.parquet")   # country × race × article group (B)
pairs    = pd.read_csv("data/processed/race_pairs_us.csv")                # US race pairs (A)
races    = pd.read_csv("data/reference/races.csv")                        # 2023–2026 calendar

# Always apply these filters before modeling
outcomes = outcomes[(~outcomes["has_gap"]) & (outcomes["in_model_window"])]
```

---

## Using Claude Code for your analysis

The repo is set up so Claude Code has all the context it needs.

1. Open the repo folder in VS Code and start Claude Code. It reads **`CLAUDE.md`** automatically (project context and hard rules).
2. Open `docs/MODELING_PLAN.md`, find your analysis (A, B, C or D), and **paste the "Claude Code prompt"** written under it.
3. Claude Code builds `notebooks/<X>_<name>.ipynb`, saves the outputs to `outputs/<X>/`, and writes `summary_<X>.md` for Ken.
4. **Review before committing.** Check that the filters were applied, the comparison pool is `is_donor_primary`, and every check in the spec was run.
5. If Claude Code wants to change a specification or touch `data/`, **say no** and raise it with the group (or with Pranav, for data).

**Useful follow-ups to ask Claude Code:**
- "Explain this result in two sentences for a non-technical reader."
- "Which robustness checks failed, and what does that mean?"
- "Make the figure title state the takeaway."

---

## ⚠️ Rules for modelers

| Rule | Why |
|---|---|
| Filter `has_gap == False` and `in_model_window == True` | Removes missing or partial data (incl. **no US data before 2023-09-20**) and India before 2024 |
| **0 views ≠ zero readers** | Wikimedia only publishes counts above a threshold; 0 means "below threshold" |
| **Primary outcome = `O3_norm`** | That year's race article + the main Formula One article, race day + the day after, per 1M English Wikipedia views. This is the version that passed validation (D10) |
| **Report raw and normalized** | US Wikipedia traffic overall fell ~10% in 2026 (D11) |
| **Comparison pool = `is_donor_primary`** | Countries with no home driver in 2025–26; removes 2025 hype markets like GB and AU (D11). Sensitivity: `is_donor_auto` |
| **India is reverse-treated** (`is_reverse_treated`) | Watching got much cheaper in 2024 (FanCode); never a comparison country across 2023–24 (D6) |
| **Nielsen changed its method in late 2025** (`is_big_data_panel`) | Show viewership results with and without those 5 races (D2) |
| Never edit `data/` by hand | Data changes go through Pranav plus a `DECISIONS.md` entry |

**Key columns:** `us_access_tier` (`cable_espn`, `free_broadcast_abc`, `paywalled`, `free_main_feed`, `free_altcast_only`, `paid_simulcast`), `is_treated` (US), `post` (2026), `article_group` (`casual`, `core`, `race_specific`, `driver`, `team`, `control_*`). Every column is defined in `docs/data_dictionary.md`.

---

## What's in the repo

```
f1-apple-tv/
├── README.md                 ← you are here
├── CLAUDE.md                 context + rules Claude Code reads automatically
├── SPEC.md                   how the data pipeline was built
├── config.yaml               settings (dates, windows, article groups)
├── Makefile                  rebuild commands (Pranav)
├── data/
│   ├── reference/            lookup tables + manual files
│   │   ├── f1_manual_files.xlsx       source of truth for the 3 manual CSVs
│   │   ├── viewership_us_manual.csv   US Nielsen audience per race (52 races, from press releases)
│   │   ├── treatment_manual.csv       broadcaster × country × season
│   │   ├── race_exceptions_manual.csv free / simulcast / Tubi races
│   │   ├── home_drivers.csv           drivers' nationality by season
│   │   └── articles.csv, races.csv, race_controls.csv
│   └── processed/            analysis-ready data
│       ├── panel_race_outcomes.parquet   country × race (A, C, D)
│       ├── race_pairs_us.csv             US race pairs (A)
│       ├── panel_race_weekend.parquet    country × race × article group (B)
│       ├── panel_daily.parquet, pageviews/, country_totals_daily.parquet
├── src/                      pipeline scripts (Pranav)
├── notebooks/                modeling: <A|B|C|D>_<name>.ipynb
├── outputs/                  figures, tables, summary_<X>.md per analysis
├── reports/qa/               qa_report.md, proxy_v2.md (+ plots)
└── docs/
    ├── DECISIONS.md          every data decision and why
    ├── MODELING_PLAN.md      hypotheses, specs, Claude Code prompts, report structure
    ├── DATA_PREP_TASK.md     how the modeling inputs are built
    ├── data_dictionary.md    every column, every file
    └── data_quality_log.md   known gaps and issues
```

---

## Data sources

| Source | What we use | How |
|---|---|---|
| Wikimedia differential-privacy pageviews | Daily views by country × article, Feb 2023 – Dec 2026 | Free download, filtered while streaming |
| Jolpica-F1 API | Calendar, results, drivers, Wikipedia links | Free API |
| OpenF1 API | Session start times, cancellations | Free API |
| Wikipedia / Wikidata API | Stable page IDs for each article | Free API |
| Press releases (ESPN, Racer, Blackbook, etc.) | US Nielsen audiences, broadcasters, free races | Compiled by hand, source URL on every row |

Known data issues (no US data before Sep 20, 2023; missing days in 2023; the empty Brazil 2026 file; others) are in `docs/data_quality_log.md`.

---

## Rebuilding the data (Pranav)

```bash
make all               # full rebuild
make manual            # after editing f1_manual_files.xlsx
make panel qa          # panels + QA report
make proxy2            # proxy validation v2
make modeling_inputs   # panel_race_outcomes, race_pairs_us, home drivers, donor flags
make all REFRESH=1     # data freeze: refetch latest days and APIs
```

Modelers never need to run these.

---

## Git workflow

```bash
git pull                                    # always, before you start
# …work in notebooks/ and outputs/…
git add notebooks/ outputs/
git commit -m "A: dose-response first pass"
git push
```

Don't commit raw downloads or files over 50 MB. If you hit a merge conflict in a notebook, message the group before resolving it.
