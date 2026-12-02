"""QA checks and reports (SPEC.md §7.5)."""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

import matplotlib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from common import (PROCESSED, QA, REFERENCE, get_logger, load_articles, load_config, load_manual,
                    load_viewership, match_articles)

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

log = get_logger("qa")

# Observed in the real files on 2026-11-16; views are fixed once published.
REGRESSION = [
    ("2025-05-04", "US", "Q1968", 4065),
    ("2025-05-04", "GB", "Q1968", 1444),
    ("2025-05-04", "US", "2025_Miami_Grand_Prix", 2302),
    ("2026-05-03", "US", "Q1968", 3176),
    ("2026-05-03", "US", "2026_Miami_Grand_Prix", 2292),
    ("2026-05-03", "GB", "2026_Miami_Grand_Prix", 1424),
]


def regression_checks() -> pd.DataFrame:
    """Compare the six reference values with the stored rows (matched on item_id)."""
    articles = load_articles()
    index_of = {title: i for i, title in articles["title"].items()}
    qid_index = {qid: i for i, qid in articles["item_id"].items() if qid}
    results = []
    for day, country, item, expected in REGRESSION:
        article = qid_index.get(item) if item.startswith("Q") else index_of.get(item)
        path = PROCESSED / "pageviews" / f"{day[:7]}.parquet"
        observed, titles = None, ""
        if article is not None and path.exists():
            rows = pq.read_table(path, filters=[
                ("date", "=", date.fromisoformat(day)), ("country_code", "=", country)]).to_pandas()
            rows = rows[(match_articles(rows, articles) == article).fillna(False)]
            if len(rows):
                observed = int(rows["views"].sum())
                titles = ";".join(sorted(rows["page_title"]))
        results.append({
            "date": day, "country": country, "item": item, "page_title_in_file": titles,
            "expected": expected, "observed": observed,
            "pass": observed == expected,
        })
    return pd.DataFrame(results).astype({"observed": "Int64"})


# Missing or empty days named in SPEC §9; the 2023 days turned out to hold partial files.
KNOWN_LOW_COVERAGE = ["2023-06-19", "2023-10-25", "2023-11-13", "2023-11-17", "2023-11-19",
                      "2023-11-23", "2023-11-27"]
KNOWN_EMPTY = ["2026-11-08"]
PASS_CORRELATION = 0.5
PLOT_COUNTRIES = ["US", "GB", "CA", "AU"]
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # validated order, light surface


def md_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "_none_\n"
    def cell(v):
        if pd.isna(v):
            return ""
        if isinstance(v, (float, np.floating)):
            return f"{v:,.3f}"
        return str(v).replace("|", "\\|")
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def ranges(days: list[date]) -> str:
    """Compact '2026-11-29 to 2026-12-07' style listing."""
    out, days = [], sorted(days)
    for d in days:
        if out and d - out[-1][1] == timedelta(days=1):
            out[-1][1] = d
        else:
            out.append([d, d])
    return ", ".join(str(a) if a == b else f"{a} to {b}" for a, b in out)


class Report:
    def __init__(self):
        self.parts, self.checks = [], []

    def add(self, text: str = ""):
        self.parts.append(text)

    def check(self, name: str, status: str, detail: str):
        """status: PASS, WARN or FAIL. Any FAIL makes `make qa` exit non-zero."""
        self.checks.append({"check": name, "status": status, "detail": detail})


# ------------------------------------------------------------------ checks
def check_regression(report: Report):
    results = regression_checks()
    ok = bool(results["pass"].all())
    report.check("Regression values", "PASS" if ok else "FAIL",
                 f"{int(results['pass'].sum())} of {len(results)} match")
    report.add("## Regression values\n")
    report.add(md_table(results))


def check_manifest(cfg, report: Report, manifest: pd.DataFrame):
    start, end = (date.fromisoformat(cfg["pageviews"][k]) for k in ("start_date", "end_date"))
    expected = {start + timedelta(days=i) for i in range((end - start).days + 1)}
    days = [date.fromisoformat(d) for d in manifest["date"]]
    absent, duplicated = expected - set(days), len(days) - len(set(days))
    report.check("Manifest has one row per date", "PASS" if not absent and not duplicated else "FAIL",
                 f"{len(expected)} dates expected; {len(absent)} absent; {duplicated} duplicate rows"
                 + (f" (absent: {ranges(list(absent))})" if absent else ""))

    report.add("## Pull status\n")
    counts = manifest["status"].value_counts().rename_axis("status").reset_index(name="days")
    report.add(md_table(counts))
    published = [d for d, s in zip(days, manifest["status"]) if s == "ok"]
    report.add(f"Last day with data: **{max(published)}**.\n" if published else "")
    bad = manifest[manifest["status"] != "ok"]
    report.add("Every status that is not `ok`:\n")
    listing = [{"status": s, "days": len(g), "dates": ranges([date.fromisoformat(d) for d in g["date"]])}
               for s, g in bad.groupby("status")]
    report.add(md_table(pd.DataFrame(listing)))
    errors = int((bad["status"] == "error").sum())
    report.check("Download errors", "PASS" if not errors else "FAIL", f"{errors} day(s) with status error")
    after = date.fromisoformat(max(manifest.loc[manifest["status"] == "ok", "date"]))
    gaps = [date.fromisoformat(d) for d, s in zip(bad["date"], bad["status"])
            if date.fromisoformat(d) < after and d not in KNOWN_EMPTY]
    report.check("No unexplained non-ok day before the last published day", "PASS" if not gaps else "WARN",
                 ranges(gaps) if gaps else "only known days")


def check_coverage(cfg, report: Report, manifest: pd.DataFrame, totals: pd.DataFrame):
    quality = cfg["data_quality"]
    threshold = quality["low_coverage_threshold"]
    low, high = (date.fromisoformat(d) for d in quality["us_low_coverage_window"])

    # US rows before 2023-09-20 exist (older method, >= 450 views) apart from a few stray rows.
    # Fail only if a day is big enough to be a backfill at the normal threshold.
    us = totals[(totals["country_code"] == "US") & totals["date"].between(low, high)]
    limit = quality["us_window_max_rows"]
    large = us[us["rows_all"] > limit]
    report.check(f"No US backfill at the normal threshold, {low} to {high}",
                 "PASS" if large.empty else "FAIL",
                 f"{len(us)} days with US rows, largest {us['rows_all'].max() if len(us) else 0:,} "
                 f"(limit {limit:,})" if large.empty
                 else f"over {limit:,} US rows on {ranges(list(large['date']))}")
    stray = us[us["min_views"] < threshold]
    report.check(f"US rows in that window are all >= {threshold} views",
                 "PASS" if stray.empty else "WARN",
                 "all" if stray.empty else
                 f"{len(stray)} of {len(us)} days have at least one row below it (lowest {stray['min_views'].min()})")
    if len(stray):
        report.add("## US rows below the older-method threshold\n")
        report.add(f"Days from {low} to {high} with at least one US row under {threshold} views: "
                   f"{ranges(list(stray['date']))}\n")

    status = dict(zip(manifest["date"], manifest["status"]))
    table = []
    for day in KNOWN_LOW_COVERAGE + KNOWN_EMPTY + quality["partial_days"]:
        rows = totals[totals["date"] == date.fromisoformat(day)]
        table.append({
            "date": day, "status": status.get(day, "not requested"),
            "rows_all": int(rows["rows_all"].sum()) if len(rows) else 0,
            "lowest_views": int(rows["min_views"].min()) if len(rows) else None,
            "flagged_in_panel": bool(day in quality["low_coverage_days"] + quality["partial_days"]
                                     or status.get(day) != "ok"),
        })
    table = pd.DataFrame(table).astype({"lowest_views": "Int64"})
    report.add("## Known problem days\n")
    report.add(md_table(table))
    report.check("Known problem days are flagged", "PASS" if table["flagged_in_panel"].all() else "FAIL",
                 f"{int(table['flagged_in_panel'].sum())} of {len(table)}")
    changed = table[table["date"].isin(KNOWN_EMPTY) & (table["status"] == "ok")]
    if len(changed):
        report.check("Previously empty day now has data", "WARN", ", ".join(changed["date"]))
    seven = totals[totals["date"].isin([date.fromisoformat(d) for d in KNOWN_LOW_COVERAGE])]
    normal = seven[seven["min_views"] < threshold]
    report.check(f"The seven 2023 partial days contain only rows >= {threshold}",
                 "PASS" if normal.empty else "WARN",
                 "all countries" if normal.empty else
                 f"{len(normal)} country-days below it, countries: {sorted(set(normal['country_code']))[:15]}")

    # New problems: days much smaller than their neighbours, or entirely high-threshold.
    daily = totals.groupby("date").agg(rows_all=("rows_all", "sum"), lowest=("min_views", "min"))
    full = daily.reindex(pd.date_range(min(daily.index), max(daily.index)).date)
    typical = full["rows_all"].rolling(29, center=True, min_periods=7).median()
    listed = {date.fromisoformat(d) for d in quality["low_coverage_days"] + quality["partial_days"]}
    odd = daily[(daily["rows_all"] < 0.75 * typical.reindex(daily.index)) | (daily["lowest"] >= threshold)]
    odd = odd[~odd.index.isin(listed)]
    found = pd.DataFrame({"date": odd.index, "rows_all": odd["rows_all"].to_numpy(),
                          "typical_rows": typical.reindex(odd.index).round().to_numpy(),
                          "lowest_views": odd["lowest"].to_numpy()})
    report.add("## Unlisted unusual days\n")
    report.add("Days with under 75% of the 29-day median row count, or no row under "
               f"{threshold} views, that are not in `config.data_quality`.\n")
    report.add(md_table(found))
    report.check("No new unusual days", "PASS" if found.empty else "WARN",
                 f"{len(found)} day(s); review and add to config and the data quality log" if len(found) else "none")


def check_race_windows(cfg, report: Report, races: pd.DataFrame, panel: pd.DataFrame):
    held = set(races.loc[~races["is_cancelled"], "race_id"])
    rows = panel[(panel["window"] == "weekend") & (panel["article_group"] == "f1_total")
                 & panel["country_code"].isin(["US", "GB"])]
    present = set(zip(rows["race_id"], rows["country_code"]))
    absent = [(r, c) for r in sorted(held) for c in ("US", "GB") if (r, c) not in present]
    report.check("Every race has a weekend window for US and GB", "PASS" if not absent else "FAIL",
                 f"{len(held)} races" if not absent else f"missing: {absent[:20]}")
    short = rows[rows["n_days_observed"] < rows["n_days_expected"]]
    report.add("## Race weekends with missing days (US and GB)\n")
    report.add(md_table(short[["race_id", "race_name", "race_date", "country_code", "n_days_observed",
                               "n_days_expected"]].sort_values(["race_date", "country_code"])))
    flagged = rows[rows["has_gap"]].groupby("country_code")["race_id"].nunique().to_dict()
    report.add(f"Weekend windows with `has_gap` (any cause): {flagged}\n")


def check_baselines(cfg, report: Report, races: pd.DataFrame):
    """SPEC §4 calls the baseline window a quiet week; count the races where it is not."""
    held = races[~races["is_cancelled"]]
    dates = pd.to_datetime(held["race_date"])
    (w_low, w_high), (b_low, b_high) = (cfg["panel"][f"{w}_window_days"] for w in ("weekend", "baseline"))
    day = pd.Timedelta(days=1)
    overlap = [bool(((dates + w_high * day >= d + b_low * day) & (dates + w_low * day <= d + b_high * day)
                     & (dates != d)).any()) for d in dates]
    report.check("Baseline windows are free of other race weekends", "PASS" if not any(overlap) else "WARN",
                 f"{sum(overlap)} of {len(overlap)} races have another race weekend inside the baseline window")


def check_item_ids(report: Report):
    """Rows whose item_id names an article but whose page_id does not: left out of the panels."""
    articles = load_articles()
    title_of = {q: t for q, t in zip(articles["item_id"], articles["title"]) if q}
    found = []
    for path in sorted((PROCESSED / "pageviews").glob("*.parquet")):
        rows = pq.read_table(path, columns=["date", "page_id", "page_title", "item_id", "views"],
                             filters=[("item_id", "in", list(title_of))]).to_pandas()
        found.append(rows[match_articles(rows, articles).isna().to_numpy()])
    rows = pd.concat(found, ignore_index=True)
    table = (rows.assign(tagged_as=rows["item_id"].map(title_of))
             .groupby(["page_id", "tagged_as"])
             .agg(page_title=("page_title", "first"), rows=("views", "size"), views=("views", "sum"),
                  first=("date", "min"), last=("date", "max"))
             .reset_index().sort_values("views", ascending=False))
    report.add("## Rows matching an article by item_id only (excluded)\n")
    report.add("Check each title: an unrelated page is a bad ID in the source. A title that really is "
               "the article would mean its page_id changed (add it to articles_manual.csv).\n")
    report.add(md_table(table))
    report.check("No rows match by item_id alone", "PASS" if table.empty else "WARN",
                 f"{len(rows)} rows on {table['page_id'].nunique()} pages, {int(rows['views'].sum()):,} "
                 "views, excluded" if len(rows) else "none")


def donors_section(report: Report):
    table = pd.read_csv(QA / "donor_eligibility.csv", keep_default_na=False)
    chosen = table[table["is_donor_auto"]]
    report.add("## Donor eligibility\n")
    report.add(f"{len(chosen)} countries pass the coverage rule (full table: `donor_eligibility.csv`): "
               f"{', '.join(chosen['country_code'])}\n")
    core = table[table["is_donor_core"]][["country_code", "country", "n_weekends_with_views",
                                          "n_pre_weekends", "coverage", "is_donor_auto"]]
    report.add("Core donors (India is listed in `config.countries.core_donors` but excluded from the donor "
               "flags: it is reverse-treated and modeled only from 2024, DECISIONS D6):\n")
    report.add(md_table(core))
    failing = core.loc[~core["is_donor_auto"], "country_code"].tolist()
    report.check("Core donors pass the coverage rule", "PASS" if not failing else "WARN",
                 "all" if not failing else f"below threshold: {failing}")


# ------------------------------------------------------------------ plots
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c2c2c2")
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def save(fig, name: str):
    fig.savefig(QA / name, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def plot_weekly(report: Report, daily: pd.DataFrame):
    d = daily[(daily["article_group"] == "f1_total") & daily["country_code"].isin(PLOT_COUNTRIES)
              & ~daily["has_gap"]].copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["date"] >= "2023-09-01"]
    weekly = d.groupby(["country_code", pd.Grouper(key="date", freq="W-MON", label="left", closed="left")])[
        ["views", "views_en_total"]].sum(min_count=1)
    weekly["norm"] = weekly["views"] / weekly["views_en_total"] * 1e6
    fig, axes = plt.subplots(len(PLOT_COUNTRIES), 1, figsize=(11, 8.5), sharex=True)
    for ax, country in zip(axes, PLOT_COUNTRIES):
        style(ax)
        if country in weekly.index.get_level_values(0):
            series = weekly.loc[country, "norm"].asfreq("W-MON")
            ax.plot(series.index, series, color=SERIES[0], linewidth=1.6)
        ax.set_ylim(bottom=0)
        ax.axvline(pd.Timestamp("2026-01-01"), color=MUTED, linewidth=1, linestyle="--")
        ax.set_title(country, loc="left", fontsize=10, color=INK, fontweight="bold")
    axes[0].text(pd.Timestamp("2026-01-08"), 0.93, "2026 (Apple TV in US)", color=MUTED, fontsize=8,
                 transform=axes[0].get_xaxis_transform(), va="top")
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    fig.suptitle("Weekly F1 pageviews per 1M English Wikipedia views (gap days excluded; y-scales differ)",
                 x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout()
    save(fig, "weekly_f1_total.png")
    report.add("## Weekly F1 attention\n\n![Weekly f1_total views_norm](weekly_f1_total.png)\n")


def plot_race_weekends(report: Report, panel: pd.DataFrame):
    rows = panel[(panel["window"] == "weekend") & (panel["article_group"] == "f1_total")
                 & panel["country_code"].isin(["US", "GB"]) & (panel["n_days_observed"] > 0)]
    order = rows[["race_id", "race_date", "season"]].drop_duplicates().sort_values("race_date")
    position = {r: i for i, r in enumerate(order["race_id"])}
    seasons = sorted(order["season"].unique())
    fig, axes = plt.subplots(2, 1, figsize=(12, 6.5), sharex=True)
    for ax, country in zip(axes, ["US", "GB"]):
        style(ax)
        for season, color in zip(seasons, SERIES):
            part = rows[(rows["country_code"] == country) & (rows["season"] == season)]
            x = part["race_id"].map(position)
            bars = ax.bar(x, part["views_norm"], color=color, width=0.75)
            for bar, gap in zip(bars, part["has_gap"]):
                if gap:
                    bar.set_hatch("////")
                    bar.set_edgecolor("white")
        ax.set_title(country, loc="left", fontsize=10, color=INK, fontweight="bold")
    centers = [np.mean([position[r] for r in order.loc[order["season"] == s, "race_id"]]) for s in seasons]
    axes[-1].set_xticks(centers, [str(s) for s in seasons])
    axes[-1].tick_params(axis="x", length=0)
    swatches = [Patch(color=c, label=str(s)) for s, c in zip(seasons, SERIES)]
    axes[0].legend(handles=swatches, frameon=False, ncols=len(seasons), fontsize=8, loc="lower right",
                   bbox_to_anchor=(1, 1.0))
    fig.suptitle("Race-weekend F1 pageviews per 1M English Wikipedia views (hatched = gap; y-scales differ)",
                 x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout()
    save(fig, "race_weekends_us_gb.png")
    wide = rows[~rows["has_gap"]].groupby(["season", "country_code"])["views_norm"].median().unstack()
    report.add("## US vs GB race weekends\n\n![Race weekend views_norm](race_weekends_us_gb.png)\n")
    report.add("Median race-weekend `views_norm` by season (gap-free weekends):\n")
    report.add(md_table(wide.reset_index().rename_axis(columns=None)))


def plot_kept_rows(report: Report, manifest: pd.DataFrame):
    m = manifest[manifest["status"].isin(["ok", "empty"])]
    days = pd.to_datetime(m["date"])
    fig, ax = plt.subplots(figsize=(11, 3.5))
    style(ax)
    series = pd.Series(m["rows_kept"].to_numpy(), index=days).asfreq("D")
    ax.plot(series.index, series, color=SERIES[0], linewidth=0.8)
    ax.set_ylim(bottom=0)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.set_title("Rows kept per day (breaks = no file; zero = empty file)", loc="left", fontsize=12, color=INK)
    save(fig, "kept_rows_per_day.png")
    report.add("## Kept rows per day\n\n![Kept rows per day](kept_rows_per_day.png)\n")


PROXY_START, PROXY_END = pd.Timestamp("2023-09-20"), pd.Timestamp("2025-12-31")
PROXY_CONFLICT = (2024, 16)  # Italy 2024: now excluded from the CSV by import_manual (DECISIONS D8)


def correlations(sample: pd.DataFrame) -> dict:
    """Pearson and Spearman of log(views_norm) vs log(avg_viewers). Spearman is unaffected by the logs."""
    n = len(sample)
    if n < 3:
        return {"n": n, "pearson": np.nan, "spearman": np.nan, "verdict": "n/a"}
    x = np.log(sample["avg_viewers"].astype(float))
    y = np.log(sample["views_norm"].astype(float))
    pearson, spearman = float(x.corr(y)), float(x.rank().corr(y.rank()))
    passed = [pearson >= PASS_CORRELATION, spearman >= PASS_CORRELATION]
    verdict = "PASS" if all(passed) else "FAIL" if not any(passed) else "SPLIT"
    return {"n": n, "pearson": pearson, "spearman": spearman, "verdict": verdict}


def proxy_validation(report: Report, panel: pd.DataFrame):
    report.add("## Proxy validation (go/no-go)\n")
    viewership = load_viewership()
    viewership = viewership[viewership["avg_viewers"].notna()]
    scatter = QA / "proxy_validation.png"
    if viewership.empty:
        scatter.unlink(missing_ok=True)
        message = "manual viewership file has no rows with avg_viewers: no verdict yet"
        report.add(f"**NOT RUN:** {message}.\n")
        report.check("Proxy validation", "WARN", message)
        return
    us = panel[(panel["country_code"] == "US") & (panel["window"] == "weekend")
               & (panel["article_group"] == "f1_total")]
    us = us[pd.to_datetime(us["race_date"]).between(PROXY_START, PROXY_END)]
    joined = viewership.astype({"season": "int64", "round": "int64"}).merge(
        us[["season", "round", "views_norm", "has_gap", "us_access_tier"]],
        on=["season", "round"], how="inner")
    in_sample = len(joined)
    usable = joined[joined["views_norm"].gt(0) & joined["avg_viewers"].gt(0) & ~joined["has_gap"]]
    excluded = in_sample - len(usable)
    is_conflict = pd.Series([k == PROXY_CONFLICT for k in zip(usable["season"], usable["round"])],
                            index=usable.index, dtype=bool)
    big = usable["is_big_data_panel"]
    variants = [
        ("(a) all races", usable),
        ("(b) excluding Nielsen Big Data races", usable[~big]),
        ("(c) excluding Italy 2024 (already excluded from the file, D8: same as a)", usable[~is_conflict]),
        ("(d1) ABC (free broadcast) races only", usable[usable["us_access_tier"] == "free_broadcast_abc"]),
        ("(d2) cable (ESPN) races only", usable[usable["us_access_tier"] == "cable_espn"]),
    ]
    results = [(label, correlations(sample)) for label, sample in variants]
    base = results[0][1]
    if base["verdict"] == "n/a":
        message = f"only {base['n']} usable race(s); at least 3 are needed"
        report.add(f"**NOT RUN:** {message}.\n")
        report.check("Proxy validation", "WARN", message)
        return

    def fmt(r, key):
        return "n/a" if np.isnan(r[key]) else f"{r[key]:.3f}"

    table = pd.DataFrame([{"sample": label, "N": r["n"], "Pearson": fmt(r, "pearson"),
                           "Spearman": fmt(r, "spearman"), "verdict": r["verdict"]} for label, r in results])
    verdict = base["verdict"]
    changed = [label for label, r in results[1:3] if r["verdict"] != verdict]
    summary = (f"{verdict}: Pearson {base['pearson']:.3f}, Spearman {base['spearman']:.3f}, N = {base['n']} "
               f"races (threshold {PASS_CORRELATION}; {excluded} of {in_sample} races excluded for gaps or "
               "no data)")
    report.add(f"Sample: US `f1_total` weekend `views_norm`, races dated {PROXY_START.date()} to "
               f"{PROXY_END.date()}, without `has_gap` races. Correlations are of log(views_norm) with "
               "log(avg_viewers). Rule: PASS if both are >= "
               f"{PASS_CORRELATION}, FAIL if both are below, otherwise SPLIT. The verdict is for (a); (d) is "
               "descriptive.\n")
    report.add(md_table(table))
    report.add("Verdict for (a): **" + summary + "**.\n")
    report.add("Variants (b) and (c) " + ("**change** the verdict: " + "; ".join(changed) if changed else
               "do not change the verdict") + ".\n")
    report.add("Racing audiences measured with Nielsen Big Data + Panel (late 2025) may not be comparable "
               "with earlier ones (DECISIONS D2); (b) shows the effect of leaving them out.\n")

    fig, ax = plt.subplots(figsize=(6.8, 5))
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    for tier, color, label in [("free_broadcast_abc", SERIES[0], "ABC (free broadcast)"),
                               ("cable_espn", SERIES[1], "Cable (ESPN/ESPN2)")]:
        for is_big, marker, suffix in [(False, "o", ""), (True, "D", ", Nielsen Big Data")]:
            part = usable[(usable["us_access_tier"] == tier) & (usable["is_big_data_panel"] == is_big)]
            if part.empty:
                continue
            ax.scatter(np.log(part["avg_viewers"].astype(float)), np.log(part["views_norm"].astype(float)),
                       s=45, color=color, marker=marker, edgecolor="white", label=label + suffix)
    ax.set_xlabel("log(average US TV viewers)", color=MUTED, fontsize=9)
    ax.set_ylabel("log(US race-weekend views_norm)", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.set_title("US TV audience vs Wikipedia attention, 2023-09 to 2025", loc="left", fontsize=12, color=INK)
    save(fig, "proxy_validation.png")
    report.add("![Proxy validation scatter](proxy_validation.png)\n")
    report.check("Proxy validation", "PASS" if verdict == "PASS" else "WARN", summary)


def full_report() -> Report:
    cfg = load_config()
    needed = ["pull_manifest.csv", "country_totals_daily.parquet", "panel_daily.parquet",
              "panel_race_weekend.parquet"]
    if absent := [n for n in needed if not (PROCESSED / n).exists()]:
        sys.exit(f"missing {absent}: run `make pageviews` and `make panel` first")
    manifest = pd.read_csv(PROCESSED / "pull_manifest.csv", dtype={"date": str, "status": str})
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    daily = pd.read_parquet(PROCESSED / "panel_daily.parquet",
                            filters=[("country_code", "in", PLOT_COUNTRIES)])
    panel = pd.read_parquet(PROCESSED / "panel_race_weekend.parquet")
    races = pd.read_csv(REFERENCE / "races.csv")

    report = Report()
    check_regression(report)
    check_manifest(cfg, report, manifest)
    check_coverage(cfg, report, manifest, totals)
    check_race_windows(cfg, report, races, panel)
    check_baselines(cfg, report, races)
    check_item_ids(report)
    donors_section(report)
    plot_weekly(report, daily)
    plot_race_weekends(report, panel)
    plot_kept_rows(report, manifest)
    proxy_validation(report, panel)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regression", action="store_true", help="run only the regression values")
    args = parser.parse_args()
    if args.regression:
        results = regression_checks()
        print(results.to_string(index=False))
        if not results["pass"].all():
            sys.exit(f"REGRESSION FAILED: {int((~results['pass']).sum())} of {len(results)} values differ")
        log.info("All %d regression values match", len(results))
        return

    QA.mkdir(parents=True, exist_ok=True)
    report = full_report()
    checks = pd.DataFrame(report.checks)
    text = "\n".join(["# QA report\n",
                      "Generated by `make qa`. Do not edit by hand.\n",
                      "## Summary\n", md_table(checks), *report.parts])
    (QA / "qa_report.md").write_text(text, encoding="utf-8")
    for c in report.checks:
        log.info("%-4s %s: %s", c["status"], c["check"], c["detail"])
    if (checks["status"] == "FAIL").any():
        sys.exit("QA FAILED: see reports/qa/qa_report.md")
    log.info("Wrote reports/qa/qa_report.md")


if __name__ == "__main__":
    main()
