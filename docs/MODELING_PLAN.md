# Modeling plan: did Apple's F1 paywall cost F1 its US fans?

**Read first:** `README.md` → `docs/DECISIONS.md` → this file. `CLAUDE.md` (repo root) gives Claude Code the same context automatically.

## Team and ownership (final)

| Who | Owns | Delivers |
|---|---|---|
| **Pranav** | Data extraction, cleaning, loading (`docs/DATA_PREP_TASK.md`) | Analysis-ready tables in `data/processed/`. **Modeling starts when these exist.** |
| **Yash** | Modeling: **A** (within-US dose-response) + **B** (casual vs core triple difference) | `outputs/A/`, `outputs/B/` + a results summary for each (§6) |
| **Forum** | Modeling: **C** (cross-country synthetic DiD) + **D** (India price cut) | `outputs/C/`, `outputs/D/` + a results summary for each (§6) |
| **Ken** | Report: 11 pages max (≤8-page executive summary + ≤3-page appendix). The executive summary covers **Question, Hypothesis, Method, Findings, Recommendation** | Final PDF. Ken does no modeling; Yash and Forum hand him results summaries and recommendations |

Yash and Forum can rebalance A–D between them as they see fit. The split above groups similar methods: A and B are fixed-effects regressions; C and D are synthetic DiD.

---

## 1. The question and hypotheses

**Business question.** In 2026 F1 moved its US rights from ESPN/ABC (cable plus 5 free ABC races per season) to an exclusive Apple TV subscription, at about $140M/yr vs ESPN's ~$90M. Did F1 trade US reach for rights money, and which fans did it lose? Liberty Media decides in 2030 whether to renew. Every league weighing a streaming exclusive faces the same trade-off.

| # | Hypothesis | Analysis | Owner |
|---|---|---|---|
| H1 | The paywall reduced total US F1 attention below what it would otherwise have been | **C** | Forum |
| H2 | **Dose-response:** the more access a race lost, the bigger its US drop | **A** (headline) | Yash |
| H3 | **Casual fans left, core fans stayed** | **B** | Yash |
| H4 | **Price works both ways:** when India got a much cheaper option (FanCode, 2024), attention rose | **D** (bonus) | Forum |

**A well-explored null result is acceptable** (syllabus). "The 2026 drop was global, and the paywall added no measurable US-specific loss" would be a strong finding, and it would contradict Samba TV's −66% claims.

## 2. What we already know (don't redo)

| Fact | Number | Where |
|---|---|---|
| Pageviews track TV audiences, once race timing is held fixed | coef 0.45, p<0.001, ΔR² ≈ 0.09, partial r 0.52 (v2 PASS, Italy dropped → N=51; see the latest `proxy_v2.md`) | `reports/qa/proxy_v2.md`, D10 |
| F1 attention 2026 vs 2025 (normalized) | US −27%, GB −29%, CA −43%, AU −54%, median comparison country −32% | same, Part B; D11 |
| US sports pages (non-F1) over the same period | +8%, so the decline is F1-specific | same |
| US Wikipedia traffic overall | −10% (comparison median +3%), so **report raw and normalized** | same |
| Competing 2026 claims | Samba: US homes −68% Miami, −66% Monaco · Liberty: hours watched +13% | press |

**Why this shapes the design.** A simple "US vs the rest of the world" comparison would say the US held up *better* in 2026. That's probably an artifact: countries with a home driver who had a big 2025 (Piastri for AU, Norris for GB) started from inflated baselines. So the headline evidence comes from designs that cancel the global decline (A, B), and the cross-country design (C) uses a carefully chosen comparison pool.

## 3. Data you'll use (built by Pranav; see `docs/DATA_PREP_TASK.md`)

| File | Grain | Use for |
|---|---|---|
| `data/processed/panel_race_outcomes.parquet` | country × race | A, C, D. Main outcome `O3_norm` |
| `data/processed/race_pairs_us.csv` | one row per US race pair (2026↔2025, 2025↔2024) | A |
| `data/processed/panel_race_weekend.parquet` | country × race × article_group | B (casual vs core) |
| `data/reference/home_drivers.csv` | country × season | Comparison-pool rule |
| `data/reference/races.csv` | race | Calendar, `us_access_tier`, start times |

**Must-follow rules** (also in README and CLAUDE.md):
- Filter `has_gap == False` and `in_model_window == True`.
- `0 views` = below the publication threshold, not zero readers.
- India is reverse-treated (D6): never a comparison country for windows spanning 2023–24.
- **Primary outcome = `O3_norm`** (that year's race article + the main Formula One article, race day + the day after, per 1M English Wikipedia views). Secondary outcome: `f1_total_norm`. Always also show raw.
- Show results with and without the 5 races measured under Nielsen's new method (`is_big_data_panel`, D2) wherever viewership is used.
- **Comparison pool:** `is_donor_primary` (auto-eligible, no home driver in 2025 or 2026, not India). Sensitivity check: `is_donor_auto` (all 46).

---

## 4. The analyses

Each analysis below has: the idea, the exact spec, the checks, the outputs, and a **Claude Code prompt** you can paste.

### A. Within-US dose-response by access level (Yash). Headline.

**Idea.** Compare each 2026 US race with the *same race* in 2025, net of how the comparison countries changed on that same race. The global F1 slump and race-specific excitement cancel out. What remains is the US-specific change, which we compare across how much access each race lost.

**Spec.**
- `y = log(O3_norm)`. Benchmark `ȳ_D,r` = mean of `y` across `is_donor_primary` countries for race r.
- Per race pair: `D_r = (y_US,r,2026 − ȳ_D,r,2026) − (y_US,r,2025 − ȳ_D,r,2025)`. Pairs match on `circuit_id`.
- Transitions (2025 ABC races = Miami, Monaco, Canada, Austin, Mexico):

| Transition | Races | Expected `D_r` |
|---|---|---|
| ABC (free) → paywall | Monaco, Mexico | most negative |
| ABC (free) → paid simulcast (Netflix) | Canada | negative |
| ABC (free) → free Tubi altcast | Miami, Austin | mildly negative |
| Cable → paywall (**reference**) | most races | negative |
| Cable → free main feed | Austria, Las Vegas | ≈ 0 or positive |

- Model: `D_r = α + Σ β_transition · 1[transition] + ε`. Categories with 1–2 races are small, so **plot every race's `D_r`**. The *ranking* is the evidence.
- **Inference:** randomization inference. Permute transition labels across 2026 races 10,000 times (seed 431) and report permutation p-values for (i) the ABC→paywall vs cable→paywall gap and (ii) a monotone trend across access levels. HC1 SEs as a cross-check only.

**Checks:**
1. **Placebo:** the same computation for 2024→2025, when access didn't change. The ABC-vs-cable gap should be ≈ 0.
2. Benchmark against `is_donor_auto` instead of primary.
3. Raw instead of normalized.
4. `f1_total_norm` instead of `O3_norm`.
5. Drop the three US-hosted races.

**Outputs** (`outputs/A/`): `fig_A_dose_response.png` (dots = races, grouped by transition, mean ± 95% CI); `fig_A_placebo.png`; `tab_A.csv`; `summary_A.md` (§6).

> **Claude Code prompt (A):**
> Read CLAUDE.md, docs/DECISIONS.md and section 4A of docs/MODELING_PLAN.md. Create notebooks/A_yash.ipynb implementing analysis A exactly as specified: build D_r from data/processed/race_pairs_us.csv and panel_race_outcomes.parquet, fit the transition model, run randomization inference (10,000 permutations, seed 431), run all 5 checks including the 2024→2025 placebo, and save every output listed to outputs/A/. Then write outputs/A/summary_A.md using the template in section 6 of the modeling plan. Explain each step in markdown cells so a non-technical reader can follow. Stop and ask me if any input file or column is missing; don't invent data.

### B. Casual vs core fans, triple difference (Yash)

**Idea.** Inside each country, compare casual-fan pages with core-fan pages. Anything that hits a whole country cancels out: the global slump, AI search taking Wikipedia traffic, home-driver hype. The question is whether US casual attention fell more than core attention, *beyond the same gap abroad*.

**Spec.**
- Data: `panel_race_weekend`, `window == "weekend"`, `article_group ∈ {casual, core}`, countries = US + `is_donor_primary`, races 2023-09-20 onward, standard filters.
- Poisson pseudo-maximum likelihood (handles zeros), `pyfixest.fepois`:
  `views_sum ~ US × casual × post | country^race + group^race + country^group`, with `log(views_en_total_sum)` as an offset.
- Key coefficient: `US × casual × post`. **β < 0 supports H3.** `exp(β) − 1` = the % difference.
- SEs clustered by country, plus a wild cluster bootstrap (few clusters).
- Event study: replace `post` with season dummies (2023 = reference) to show pre-trends.

**Checks:**
1. `is_donor_auto` pool.
2. OLS on log(1 + views_norm).
3. Drop driver/team groups; also try `race_specific` vs `core`.
4. Exclude the three US-hosted races.

**Outputs** (`outputs/B/`): `tab_B.csv`, `fig_B_event_study.png`, `summary_B.md`.

> **Claude Code prompt (B):**
> Read CLAUDE.md, docs/DECISIONS.md and section 4B of docs/MODELING_PLAN.md. Create notebooks/B_yash.ipynb implementing analysis B exactly as specified (Poisson PPML triple difference with pyfixest, offset by views_en_total_sum, clustered and wild-bootstrap SEs, season event study, all 4 checks). Save outputs to outputs/B/ and write outputs/B/summary_B.md using the section 6 template. Explain each step in markdown cells. Ask before changing any spec.

### C. Cross-country synthetic difference-in-differences (Forum). Supporting.

**Why this analysis, and why synthetic control?**
A and B give *relative* effects: free vs paywalled races, casual vs core fans. Neither answers H1, **"how much lower is total US F1 attention than it would have been without the paywall?"** For that we need a counterfactual for the US as a whole.

There is no A/B test here. Apple didn't randomize which fans got the paywall, and the whole country was treated at once. That puts us in the course's **"quasi-experimental design"** toolkit (Session 1: A/B testing and quasi-experimental design), where you build a credible control group from observational data:
- **Plain difference-in-differences** would compare the US with one control country, or an average of several. It needs **parallel trends**, and Part B shows comparison countries moved very differently in 2026 (−29% to −54%). No single country is a trustworthy control.
- **Synthetic control** is built for exactly this: **one treated unit (the US), many possible controls, no randomization.** It weights the comparison countries so the weighted mix tracks US F1 attention closely *before* 2026. If the match is good over about 50 pre-switch races, its 2026 path is a credible "US without the paywall."
- **Synthetic DiD** (Arkhangelsky et al., 2021) combines the two. It also weights pre-period races and allows a level difference, which makes it more robust than either alone.

So it doesn't replace an unreliable A/B test. It's what you use when an A/B test is impossible and only one aggregate unit is treated. It's a supporting result because it's the design most exposed to the comparison-country problem (D11). If it agrees with A and B, the story is strong; if it doesn't, the comparison-pool rule is the first suspect.

**Spec.**
- Unit = country; time = race weekend in calendar order; outcome `log(O3_norm)` (secondary `log(f1_total_norm)`); treated = US from the first 2026 race; pre-period from 2023-09-20.
- Comparison pool = `is_donor_primary`; sensitivity = `is_donor_auto`.
- Estimator: synthetic DiD (Python `synthdid` package, or R `synthdid`). Cross-check: augmented synthetic control (`pysyncon`).
- Report the ATT in log points and in % (`exp(ATT) − 1`), with placebo-based inference.

**Checks:**
1. Gap plot by race (flat before 2026).
2. Placebo across countries: treat each comparison country as if treated; where does the US rank?
3. Placebo in time: a fake switch at the start of 2025.
4. Placebo outcome: US `control_sport_norm`.
5. Raw vs normalized.
6. Drop one comparison country at a time.
7. Drop the US-hosted races.

**Outputs** (`outputs/C/`): `fig_C_synth.png`, `fig_C_placebos.png`, `tab_C.csv`, `summary_C.md`.

> **Claude Code prompt (C):**
> Read CLAUDE.md, docs/DECISIONS.md and section 4C of docs/MODELING_PLAN.md. Create notebooks/C_forum.ipynb implementing analysis C exactly as specified: synthetic DiD with the US as treated unit from the first 2026 race, outcome log(O3_norm), comparison pool is_donor_primary, plus the augmented synthetic control cross-check and all 7 checks. Save outputs to outputs/C/ and write outputs/C/summary_C.md using the section 6 template. Include a short markdown cell explaining in plain English why synthetic control is used here (one treated unit, no randomization). Ask before changing the comparison pool.

### D. India's price cut, the mirror image (Forum). Bonus.

**Idea.** In 2024 India went from F1 TV Pro only to FanCode, a much cheaper option (D6). If price drives reach, Indian F1 attention should rise relative to a synthetic India. That makes the analysis about **pricing**, not just F1.

**Spec:** same as C, with treated = IN from the first 2024 race; pre = Feb–Dec 2023 (about 19 races, a short pre-period: flag it); post = 2024–2025; comparison pool = `is_donor_primary`. Note: the 2023 US data gap doesn't matter here.

**Needed for the write-up:** a cited price comparison, F1 TV Pro India (2023) vs FanCode's F1 pass (2024). Pranav has first-hand knowledge; still find a source.

**Outputs** (`outputs/D/`): `fig_D_india.png`, `tab_D.csv`, `summary_D.md`.

> **Claude Code prompt (D):**
> Read CLAUDE.md, docs/DECISIONS.md and section 4D of docs/MODELING_PLAN.md. Create notebooks/D_forum.ipynb running the synthetic DiD for India (treated from the first 2024 race, pre-period Feb–Dec 2023) with the same checks as analysis C where feasible. Clearly flag the short pre-period. Save outputs to outputs/D/ and write outputs/D/summary_D.md using the section 6 template.

---

## 5. How to read the combined results

| A (dose-response) | B (casual vs core) | C (total US effect) | Story for the report |
|---|---|---|---|
| Graded, negative | β < 0 | negative | **Strong:** the paywall cost casual US fans; free races work as an acquisition lever |
| Graded, negative | β < 0 | ≈ 0 / positive | **Likely:** a real within-US effect; C is biased by the comparison pool or the global slump. Lead with A and B |
| Flat | β ≈ 0 | ≈ 0 | **Credible null:** the 2026 drop was global; the paywall added no measurable US loss. That contradicts Samba |
| Mixed | Mixed | Mixed | Report honestly; the appendix shows the robustness grid |

D is reported alongside, whatever happens: "when India made F1 cheaper, attention moved by X%."

## 6. Handoff to Ken: results summary template

Every `outputs/<X>/summary_<X>.md` uses exactly these headings, so Ken can write without reading code:

```
# Analysis <X>: <one-line name>
## Question it answers (1–2 sentences)
## Headline result (one sentence a manager understands, with the number)
## Key numbers (estimate, CI or p-value, N)
## Figure to use in the report (file name + one-sentence caption)
## Robustness (one line per check: holds / doesn't hold)
## Caveats (max 3 bullets)
## Recommendation implication (1–2 sentences)
## Appendix material (tables/figures that belong in the appendix)
```

## 7. Report structure (Ken)

11 pages max: **≤8-page executive summary + ≤3-page appendix** (the appendix may not introduce new findings).

| Exec summary section | Draws on |
|---|---|
| **Question** | §1; Liberty's 2030 decision; the reach vs rights-fee trade-off |
| **Hypothesis** | H1–H4 |
| **Method** | Data + proxy validation (`reports/qa/proxy_v2.md` added-variable plot); A, B, C, D in plain English; why the global decline forces within-US designs |
| **Findings** | Figures A, B, C (+ D), using §5 to frame the story |
| **Recommendation** | Implications from the summaries; e.g. renew the exclusive, renew with a free-race package, or go back to reach-first |

## 8. Out of scope for modeling: business impact (post-results research)

Converting attention effects into viewers and dollars is logged as a **separate research step after results** (DECISIONS D12). It isn't part of A–D. The planned approach: attention effect × the 0.45 elasticity (with its CI) → % viewers → × the 1.3M ESPN 2025 baseline → viewers per race, benchmarked against Samba and Liberty and set against the ~$50M/yr rights-fee gain.

## 9. Working conventions

- **Notebooks:** `notebooks/<A|B|C|D>_<name>.ipynb`. Load from `data/processed/` and `data/reference/` only.
- **Outputs:** `outputs/<A|B|C|D>/` with the file names above.
- **Packages:** `pyfixest`, `synthdid`, `pysyncon`, `statsmodels`, `matplotlib`. Add anything new to `requirements.txt`.
- **Randomness:** seed 431.
- **Figures:** the title is the takeaway sentence; units on the axes; a vertical line at the 2026 switch.
- **Git:** `git pull` before starting; commit notebooks and outputs only. **Data changes go through Pranav plus a DECISIONS.md entry.**
