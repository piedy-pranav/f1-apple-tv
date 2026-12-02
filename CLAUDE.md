# CLAUDE.md: context for Claude Code in this repo

## Project
UCLA Anderson MSBA, MGMTMSA-431 Internet Customer Analytics, final project.
**Question:** did F1's 2026 move of US rights from ESPN/ABC to an exclusive Apple TV subscription reduce US fan attention, and which fans did it lose?
**Outcome measure:** daily Wikipedia pageviews by country (Wikimedia differential-privacy dataset), validated against Nielsen TV audiences (`reports/qa/proxy_v2.md`).

## Read before doing anything
1. `README.md`: repo map and rules
2. `docs/DECISIONS.md`: every data decision (D1–D12). **It overrides SPEC.md if they conflict.**
3. `docs/MODELING_PLAN.md`: hypotheses, exact model specs (A–D), output names, results-summary template

## Team
- **Pranav:** data. The only one who changes `data/` or the pipeline.
- **Yash & Forum:** modeling (A–D) in `notebooks/`, outputs in `outputs/`.
- **Ken:** report. No code.

## Hard rules
- **Never modify** `data/processed/`, `data/reference/*.csv`, `src/`, or the panels from a modeling task. If data looks wrong, stop and tell the user to raise it with Pranav.
- **Never invent or impute data.** If a file or column is missing, stop and ask.
- Always filter `has_gap == False` and `in_model_window == True`.
- `0 views` = below the publication threshold, not zero readers.
- India (`is_reverse_treated`) is never a comparison country for windows spanning 2023–24.
- Primary outcome `O3_norm`; also report raw and `f1_total_norm` as robustness.
- Comparison pool `is_donor_primary`; sensitivity `is_donor_auto`.
- The US has no Wikimedia data before 2023-09-20.
- Seed 431 for all randomness.
- Follow the spec in MODELING_PLAN exactly. **Ask before changing a specification**, and record any agreed change in the notebook's first markdown cell.

## Conventions
- Notebooks: `notebooks/<A|B|C|D>_<name>.ipynb`; load data only from `data/processed/` and `data/reference/`.
- Outputs: `outputs/<A|B|C|D>/` using the file names in MODELING_PLAN; each ends with `summary_<X>.md` in the §6 template.
- Explain each step in markdown cells in plain English (the report writer isn't technical).
- Figures: the title is the takeaway; units on the axes; a vertical line at the 2026 switch.
- Packages: pyfixest, synthdid, pysyncon, statsmodels, matplotlib. Add new ones to `requirements.txt`.
- Git: commit notebooks and outputs only; never commit raw data or files over 50 MB.
