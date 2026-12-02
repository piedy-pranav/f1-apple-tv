"""Proxy validation v2 and the 2026 decline diagnostic (docs/PROXY_V2.md).

Writes only reports/qa/proxy_v2.md, proxy_v2_results.csv and three PNGs. Reads the processed data; changes
no panel. The primary specification (O3, M1, full sample) and its decision rule are fixed in advance.
"""
from __future__ import annotations

from datetime import date, timedelta

import matplotlib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import statsmodels.formula.api as smf

from common import PROCESSED, QA, REFERENCE, get_logger, load_articles, load_config, load_viewership

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

log = get_logger("proxy_v2")
START, END = date(2023, 9, 20), date(2025, 12, 31)
CONFLICT = (2024, 16)
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
FORMULA_ONE_QID = "Q1968"
OUTCOMES = {"O1": "f1_total, Fri-Mon", "O2": "race article, D0+D1", "O3": "race article + Formula One, D0+D1",
            "O4": "race article, D0 only", "O5": "race article + Formula One, D1 only"}
CONTROLS = ("C(start_bucket) + is_sprint_weekend + C(network_group) + C(season) + is_big_data_panel "
            "+ is_us_race")


# ------------------------------------------------------------------ data
def load_us_views() -> pd.DataFrame:
    files = sorted((PROCESSED / "pageviews").glob("*.parquet"))
    parts = [pq.read_table(f, columns=["date", "page_id", "views"], filters=[("country_code", "==", "US")])
             .to_pandas() for f in files]
    return pd.concat(parts, ignore_index=True)


def race_table(cfg) -> tuple[pd.DataFrame, pd.DataFrame]:
    races = pd.read_csv(REFERENCE / "races.csv")
    races = races[~races["is_cancelled"]].copy()
    races["race_date"] = pd.to_datetime(races["race_date"]).dt.date
    races = races[(races["race_date"] >= START) & (races["race_date"] <= END)]
    races["start_hour"] = [int(pd.Timestamp(t).hour) for t in races["us_start_et"]]
    races["start_bucket"] = pd.cut(races["start_hour"], [-1, 5, 11, 23],
                                   labels=["overnight", "morning", "afternoon_evening"]).astype(str)
    races["is_sprint_weekend"] = races["is_sprint_weekend"].astype(int)
    races["is_us_race"] = races["circuit_country"].isin(["USA", "United States"]).astype(int)
    viewers = load_viewership()
    viewers = viewers[viewers["avg_viewers"].notna()].astype({"season": "int64", "round": "int64"})
    table = races.astype({"season": "int64", "round": "int64"}).merge(
        viewers[["season", "round", "avg_viewers", "network", "is_big_data_panel"]],
        on=["season", "round"], how="inner")
    table["network_group"] = np.where(table["network"].str.contains("ABC"), "ABC", "ESPN_cable")
    table["is_big_data_panel"] = table["is_big_data_panel"].astype(int)
    table["avg_viewers"] = table["avg_viewers"].astype(float)
    return table.reset_index(drop=True), races


def build_outcomes(table, views, totals_us, manifest_ok, articles, groups):
    """Raw and normalized outcomes O1-O5 per race. Returns the table, dropped races and notes."""
    by_day = views.groupby(["date", "page_id"])["views"].sum()
    en = totals_us.set_index("date")["views_en"]
    fo = int(articles.loc[articles["item_id"] == FORMULA_ONE_QID, "page_id"].iloc[0])
    race_pages = articles[articles["entity_type"] == "race_year"].assign(
        season=lambda t: pd.to_numeric(t["season"], errors="coerce"),
        round=lambda t: pd.to_numeric(t["round"], errors="coerce")).dropna(subset=["season", "round"])
    race_page = {(int(a), int(b)): int(c) for a, b, c in zip(race_pages["season"], race_pages["round"],
                                                             race_pages["page_id"])}
    f1_pages = set(articles.loc[~groups.str.startswith("control_"), "page_id"].astype(int))
    daily_all = views.groupby("date")
    f1_daily = views[views["page_id"].isin(f1_pages)].groupby("date")["views"].sum()

    def page_sum(page, days):
        return sum(int(by_day.get((d, page), 0)) for d in days)

    rows, dropped = [], []
    for r in table.itertuples():
        d0 = r.race_date
        d1 = d0 + timedelta(days=1)
        weekend = [d0 + timedelta(days=k) for k in range(-2, 2)]
        page = race_page.get((r.season, r.round))
        bad = [d for d in weekend if d not in manifest_ok or d not in en.index]
        if bad:
            dropped.append((r.race_id, f"day(s) not ok in the manifest: {[str(d) for d in bad]}"))
            continue
        out = {"race_id": r.race_id}
        raw = {"O1": (int(sum(f1_daily.get(d, 0) for d in weekend)), weekend)}
        if page is None:
            dropped.append((r.race_id, "no race_year article (missing for O2-O5)"))
        else:
            raw["O2"] = (page_sum(page, [d0, d1]), [d0, d1])
            raw["O3"] = (page_sum(page, [d0, d1]) + page_sum(fo, [d0, d1]), [d0, d1])
            raw["O4"] = (page_sum(page, [d0]), [d0])
            raw["O5"] = (page_sum(page, [d1]) + page_sum(fo, [d1]), [d1])
        for key, (value, days) in raw.items():
            out[f"{key}_raw"] = value
            out[f"{key}_norm"] = value / float(en.loc[days].sum()) * 1e6
        rows.append(out)
    return table.merge(pd.DataFrame(rows), on="race_id", how="inner"), dropped


# ------------------------------------------------------------------ models
def fit(formula, data):
    return smf.ols(formula, data=data).fit(cov_type="HC1")


def partial_corr(data, x, y, controls):
    rx = smf.ols(f"{x} ~ {controls}", data=data).fit().resid
    ry = smf.ols(f"{y} ~ {controls}", data=data).fit().resid
    return float(np.corrcoef(rx, ry)[0, 1])


def m1_stats(data, x, controls=CONTROLS, outcome="O3", model="M1", sample="full"):
    formula0 = f"np.log(avg_viewers) ~ {controls}"
    m0 = smf.ols(formula0, data=data).fit(cov_type="HC1")
    m1 = smf.ols(f"{formula0} + np.log({x})", data=data).fit(cov_type="HC1")
    term = f"np.log({x})"
    return {"outcome": outcome, "model": model, "sample": sample, "n": int(m1.nobs),
            "coef": float(m1.params[term]), "se": float(m1.bse[term]), "p": float(m1.pvalues[term]),
            "r2_m0": float(m0.rsquared), "r2": float(m1.rsquared), "delta_r2": float(m1.rsquared - m0.rsquared),
            "partial_r": partial_corr(data.assign(lv=np.log(data["avg_viewers"]), lx=np.log(data[x])),
                                      "lx", "lv", controls),
            "pearson": np.nan, "spearman": np.nan}, m1


def run_models(data) -> list[dict]:
    results = []
    for key in OUTCOMES:
        x = f"{key}_norm"
        sub = data[data[x] > 0]
        m0 = smf.ols(f"np.log(avg_viewers) ~ {CONTROLS}", data=sub).fit(cov_type="HC1")
        results.append({"outcome": key, "model": "M0", "sample": "full", "n": int(m0.nobs), "r2": float(m0.rsquared)})
        row, _ = m1_stats(sub, x, outcome=key)
        results.append(row)
        m2 = smf.ols(f"np.log(avg_viewers) ~ np.log({x})", data=sub).fit(cov_type="HC1")
        lx, ly = np.log(sub[x]), np.log(sub["avg_viewers"])
        results.append({"outcome": key, "model": "M2", "sample": "full", "n": int(m2.nobs),
                        "coef": float(m2.params[f"np.log({x})"]), "se": float(m2.bse[f"np.log({x})"]),
                        "p": float(m2.pvalues[f"np.log({x})"]), "r2": float(m2.rsquared),
                        "pearson": float(lx.corr(ly)), "spearman": float(lx.rank().corr(ly.rank()))})
    return results


def robustness(data) -> tuple[list[dict], list[str]]:
    x = "O3_norm"
    base = data[data[x] > 0]
    rows = []
    no_network = CONTROLS.replace(" + C(network_group)", "")
    no_big = CONTROLS.replace(" + is_big_data_panel", "")
    cable = base[base["network_group"] == "ESPN_cable"]
    row, _ = m1_stats(cable, x, no_network, "O3", "M1", "1 ESPN cable only")
    rows.append(row)
    row, _ = m1_stats(base[base["is_big_data_panel"] == 0], x, no_big, "O3", "M1", "2 without Big Data races")
    rows.append(row)
    keep = ~((base["season"] == CONFLICT[0]) & (base["round"] == CONFLICT[1]))
    row, _ = m1_stats(base[keep], x, CONTROLS, "O3", "M1", "3 without 2024 R16 Italy (already excluded, D8: same as full)")
    rows.append(row)
    _, full = m1_stats(base, x)
    cooks = full.get_influence().cooks_distance[0]
    order = np.argsort(-cooks)[:3]
    top = [f"{base.iloc[i]['race_id']} {base.iloc[i]['race_name']} (D={cooks[i]:.2f})" for i in order]
    row, _ = m1_stats(base.drop(base.index[order]), x, CONTROLS, "O3", "M1", "4 without top-3 Cook's D")
    rows.append(row)
    row, _ = m1_stats(base, "O3_raw", CONTROLS, "O3", "M1", "5 raw pageviews")
    rows.append(row)
    return rows, top


def decide(row) -> str:
    if row["coef"] > 0 and row["p"] < 0.05 and row["delta_r2"] >= 0.05:
        return "PASS"
    return "WEAK" if row["coef"] > 0 and row["p"] < 0.10 else "FAIL"


def passes(row) -> bool:
    return row["coef"] > 0 and row["p"] < 0.05 and row["delta_r2"] >= 0.05


# ------------------------------------------------------------------ plots
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c2c2c2")
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_scatter(data):
    d = data[data["O3_norm"] > 0]
    x, y = np.log(d["O3_norm"]), np.log(d["avg_viewers"])
    fig, ax = plt.subplots(figsize=(7, 5.2))
    style(ax)
    colors = {"overnight": BLUE, "morning": ORANGE, "afternoon_evening": AQUA}
    for bucket, color in colors.items():
        for group, marker in [("ESPN_cable", "o"), ("ABC", "D")]:
            part = d[(d["start_bucket"] == bucket) & (d["network_group"] == group)]
            if len(part):
                ax.scatter(np.log(part["O3_norm"]), np.log(part["avg_viewers"]), s=48, color=color, marker=marker,
                           edgecolor="white", label=f"{bucket.replace('_', '/')}, {group.replace('_', ' ')}")
    slope, intercept = np.polyfit(x, y, 1)
    grid = np.linspace(x.min(), x.max(), 50)
    ax.plot(grid, intercept + slope * grid, color=INK, linewidth=1.2, label=f"M2 fit (slope {slope:.2f})")
    ax.set_xlabel("log(O3: race + Formula One articles, D0+D1, per 1M US en views)", color=MUTED, fontsize=9)
    ax.set_ylabel("log(average US TV viewers)", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=7.5, loc="best")
    ax.set_title("O3 vs US TV audience by US start time", loc="left", fontsize=12, color=INK)
    fig.savefig(QA / "proxy_v2_scatter.png", dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def plot_residuals(data):
    d = data[data["O3_norm"] > 0].assign(ly=lambda t: np.log(t["avg_viewers"]), lx=lambda t: np.log(t["O3_norm"]))
    ry = smf.ols(f"ly ~ {CONTROLS}", data=d).fit().resid
    rx = smf.ols(f"lx ~ {CONTROLS}", data=d).fit().resid
    fig, ax = plt.subplots(figsize=(6.2, 5))
    style(ax)
    ax.scatter(rx, ry, s=45, color=BLUE, edgecolor="white")
    slope, intercept = np.polyfit(rx, ry, 1)
    grid = np.linspace(rx.min(), rx.max(), 50)
    ax.plot(grid, intercept + slope * grid, color=INK, linewidth=1.2)
    ax.set_xlabel("log(O3) residual after timing, network, season, Big Data, US-race controls", color=MUTED, fontsize=8)
    ax.set_ylabel("log(viewers) residual (M0)", color=MUTED, fontsize=9)
    ax.set_title(f"Added-variable plot (slope {slope:.2f}, partial r {np.corrcoef(rx, ry)[0, 1]:.2f})",
                 loc="left", fontsize=12, color=INK)
    fig.savefig(QA / "proxy_v2_residuals.png", dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ part B
def decline_table(cfg, manifest_ok) -> pd.DataFrame:
    panel = pd.read_parquet(PROCESSED / "panel_race_weekend.parquet")
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    w = panel[(panel["window"] == "weekend") & ~panel["has_gap"] & panel["season"].isin([2025, 2026])]
    auto = sorted(panel.loc[panel["is_donor_auto"], "country_code"].unique())
    countries = ["US", "GB", "CA", "AU", "IE", "NZ"]

    def median_change(group, column, codes):
        part = w[(w["article_group"] == group) & w["country_code"].isin(sorted(set(codes)))]
        m = part.groupby(["country_code", "season"])[column].median().unstack()
        # A zero 2025 median (small countries, control pages) makes the % change undefined.
        return (100 * (m[2026] / m[2025].where(m[2025] > 0) - 1)).replace([np.inf, -np.inf], np.nan)

    # Same calendar days in both years, skipping any day not ok in either year.
    days25 = [date(2025, 3, 1) + timedelta(days=k) for k in range((date(2025, 11, 28) - date(2025, 3, 1)).days + 1)]
    pairs = [(a, date(2026, a.month, a.day)) for a in days25]
    pairs = [(a, b) for a, b in pairs if a in manifest_ok and b in manifest_ok]
    t = totals.set_index(["date", "country_code"])["views_en"]
    t25 = t.loc[[a for a, _ in pairs]].groupby("country_code").sum()
    t26 = t.loc[[b for _, b in pairs]].groupby("country_code").sum()
    wiki = 100 * (t26 / t25.reindex(t26.index) - 1)

    metrics = {
        "F1 attention (normalized)": median_change("f1_total", "views_norm", countries + auto),
        "F1 attention (raw)": median_change("f1_total", "views_sum", countries + auto),
        "Control sport (normalized)": median_change("control_sport", "views_norm", countries + auto),
        "Control motorsport (normalized)": median_change("control_motorsport", "views_norm", countries + auto),
        "All en.wikipedia views (raw)": wiki,
    }
    everyone = sorted(set(countries) | set(auto))
    table = pd.DataFrame({k: v.reindex(everyone) for k, v in metrics.items()})
    median_row = pd.DataFrame({k: [float(table.loc[auto, k].median())] for k in table}, index=["Median of donor_auto"])
    out = pd.concat([table.loc[countries], median_row])
    return out, len(auto), len(pairs)


def plot_decline(table):
    metrics = list(table.columns)
    fig, axes = plt.subplots(1, len(metrics), figsize=(14, 3.8), sharey=True)
    lo, hi = np.nanmin(table.to_numpy()), np.nanmax(table.to_numpy())
    pad = 0.18 * (hi - lo)
    for ax, metric in zip(axes, metrics):
        style(ax)
        ax.grid(axis="y", visible=False)
        values = table[metric]
        pos = np.arange(len(values))[::-1]
        ax.barh(pos, values, color=[BLUE if i != "Median of donor_auto" else ORANGE for i in values.index],
                height=0.62)
        for p, v in zip(pos, values):
            if np.isnan(v):
                ax.text(0.8, p, "n/a", va="center", fontsize=7.5, color=MUTED)
                continue
            ax.text(v + (0.8 if v >= 0 else -0.8), p, f"{v:+.0f}%", va="center", ha="left" if v >= 0 else "right",
                    fontsize=7.5, color=INK)
        ax.axvline(0, color="#c2c2c2", linewidth=1)
        ax.set_xlim(lo - pad, hi + pad)
        ax.set_title(metric, fontsize=9, color=INK, loc="left")
    axes[0].set_yticks(np.arange(len(table))[::-1], table.index, fontsize=8)
    fig.suptitle("Change 2025 to 2026, % (race-weekend medians; Mar 1-Nov 28 for all views)", x=0.01, ha="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(QA / "decline_2026.png", dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ report
def fmt(v, digits=3):
    return "" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{digits}f}"


def md(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines) + "\n"


def main():
    cfg = load_config()
    QA.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(PROCESSED / "pull_manifest.csv", dtype={"date": str, "status": str})
    manifest_ok = {date.fromisoformat(d) for d in manifest.loc[manifest["status"] == "ok", "date"]}
    articles = load_articles()
    groups = articles["entity_type"].map(cfg["article_groups"])
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    totals_us = totals[totals["country_code"] == "US"]

    table, _ = race_table(cfg)
    n_start = len(table)
    data, dropped = build_outcomes(table, load_us_views(), totals_us, manifest_ok, articles, groups)
    log.info("%d races with viewership in %s..%s; %d usable", n_start, START, END, len(data))

    # Check O1 against the committed panel (same definition as v1).
    panel = pd.read_parquet(PROCESSED / "panel_race_weekend.parquet")
    us = panel[(panel["country_code"] == "US") & (panel["window"] == "weekend") & (panel["article_group"] == "f1_total")]
    check = data.merge(us[["race_id", "views_sum"]], on="race_id")
    mismatch = int((check["O1_raw"] != check["views_sum"]).sum())
    log.info("O1 differs from panel views_sum in %d of %d races", mismatch, len(check))

    results = run_models(data)
    robust, top = robustness(data)
    columns = ["outcome", "model", "sample", "n", "coef", "se", "p", "r2_m0", "r2", "delta_r2", "partial_r",
               "pearson", "spearman"]
    frame = pd.DataFrame(results + robust).reindex(columns=columns)
    frame["sample"] = frame["sample"].fillna("full")
    frame.to_csv(QA / "proxy_v2_results.csv", index=False)

    primary = next(r for r in results if r["outcome"] == "O3" and r["model"] == "M1")
    verdict = decide(primary)
    others = [r["outcome"] for r in results if r["model"] == "M1" and r["outcome"] in ("O2", "O4", "O5") and passes(r)]
    if verdict == "FAIL" and others:
        verdict = "WEAK"
    survives = [r for r in robust if passes(r)]
    survive_text = ("survives all five robustness checks" if len(survives) == 5 else
                    f"survives {len(survives)} of 5 robustness checks (fails: "
                    + ", ".join(r["sample"] for r in robust if not passes(r)) + ")")

    plot_scatter(data)
    plot_residuals(data)
    decline, n_auto, n_days = decline_table(cfg, manifest_ok)
    plot_decline(decline)

    summary_rows = []
    for key, label in OUTCOMES.items():
        m0 = next(r for r in results if r["outcome"] == key and r["model"] == "M0")
        m1 = next(r for r in results if r["outcome"] == key and r["model"] == "M1")
        m2 = next(r for r in results if r["outcome"] == key and r["model"] == "M2")
        summary_rows.append({"outcome": f"{key} {label}", "N": m1["n"], "M0 R2": fmt(m0["r2"]),
                             "M1 coef (SE)": f"{m1['coef']:.3f} ({m1['se']:.3f})", "M1 p": fmt(m1["p"], 3),
                             "M1 R2": fmt(m1["r2"]), "dR2": fmt(m1["delta_r2"]), "partial r": fmt(m1["partial_r"], 2),
                             "M2 slope": fmt(m2["coef"], 2), "M2 R2": fmt(m2["r2"]),
                             "Pearson": fmt(m2["pearson"], 2), "Spearman": fmt(m2["spearman"], 2)})
    robust_rows = [{"check": r["sample"], "N": r["n"], "coef (SE)": f"{r['coef']:.3f} ({r['se']:.3f})",
                    "p": fmt(r["p"], 3), "dR2": fmt(r["delta_r2"]), "PASS rule holds": "yes" if passes(r) else "no"}
                   for r in robust]
    decline_out = decline.round(1).reset_index().rename(columns={"index": "country"})
    for c in decline_out.columns[1:]:
        decline_out[c] = decline_out[c].map(lambda v: "n/a" if pd.isna(v) else f"{v:+.1f}%")

    f1n, f1r = decline["F1 attention (normalized)"], decline["F1 attention (raw)"]
    sport, moto, wiki = (decline["Control sport (normalized)"], decline["Control motorsport (normalized)"],
                         decline["All en.wikipedia views (raw)"])
    reading = [
        f"- F1 attention (normalized) fell in the US by {f1n['US']:+.0f}% and in the comparison countries by "
        f"{f1n[['GB', 'CA', 'AU', 'IE', 'NZ']].min():+.0f}% to {f1n[['GB', 'CA', 'AU', 'IE', 'NZ']].max():+.0f}% "
        f"(donor median {f1n['Median of donor_auto']:+.0f}%).",
        f"- Control content moved by sport {sport['US']:+.0f}% and motorsport {moto['US']:+.0f}% in the US "
        f"(donor medians {sport['Median of donor_auto']:+.0f}% and {moto['Median of donor_auto']:+.0f}%); "
        f"all en.wikipedia views moved {wiki['US']:+.0f}% in the US ({wiki['Median of donor_auto']:+.0f}% donor median).",
        f"- Raw F1 views changed {f1r['US']:+.0f}% in the US versus {f1n['US']:+.0f}% normalized, so "
        "normalization " + ("matters" if abs(f1r["US"] - f1n["US"]) > 5 else "changes little") + " for the US."]

    lines = [
        "# Proxy validation v2 and 2026 decline diagnostic\n",
        f"## 1. Verdict: **{verdict}** (primary: O3, M1, full sample)\n",
        f"- N = {primary['n']}, coefficient on log(pageviews) = {primary['coef']:.3f} (SE {primary['se']:.3f}), "
        f"p = {primary['p']:.3f}, dR2 = {primary['delta_r2']:.3f} (M0 R2 {primary['r2_m0']:.3f}, M1 R2 {primary['r2']:.3f}), "
        f"partial r = {primary['partial_r']:.2f}.",
        "- Rule, fixed in advance: PASS = coefficient > 0, p < 0.05 and dR2 >= 0.05; WEAK = coefficient > 0 and p < 0.10, "
        "or PASS only on O2/O4/O5; otherwise FAIL.",
        f"- Robustness: the primary result {survive_text} (PASS rule applied to each).",
        f"- v1 for reference: Pearson 0.348, Spearman 0.430 (N = 50).\n",
        "## 2. All outcomes\n",
        "OLS, HC1 robust SEs. M0 = controls only; M1 = M0 + log(outcome per 1M US en views); M2 = log(viewers) on "
        "log(outcome) only. dR2 = R2(M1) - R2(M0). Controls: " + CONTROLS.replace("C(", "").replace(")", "") + ".\n",
        md(pd.DataFrame(summary_rows)),
        "## 3. Robustness (O3, M1)\n",
        md(pd.DataFrame(robust_rows)),
        f"Top-3 Cook's distance races dropped in check 4: {'; '.join(top)}.\n",
        "## 4. Plots\n",
        "![O3 scatter](proxy_v2_scatter.png)\n",
        "![Added-variable plot](proxy_v2_residuals.png)\n",
        "## 5. Part B: is the 2026 decline F1-specific? (descriptive)\n",
        f"Race-weekend medians of gap-free weekends, 2025 vs 2026 (2026 has no Abu Dhabi data yet). All-views row: "
        f"raw en.wikipedia views, the {n_days} calendar days from Mar 1 to Nov 28 that are `ok` in both years. "
        f"'Median of donor_auto' is the median across the {n_auto} auto-donor countries of each country's % change.\n",
        md(decline_out),
        "![2026 decline](decline_2026.png)\n",
        *reading, "",
        "## 6. Notes\n",
        f"- Sample: {n_start} races with viewership in 2023-09-20..2025-12-31; {len(data)} usable. "
        f"{'Dropped: ' + '; '.join(f'{a} ({b})' for a, b in dropped) if dropped else 'None dropped for missing files or articles.'}",
        f"- O1 equals the panel's `f1_total` weekend sum for all races except {mismatch}.",
        "- Gap rule follows PROXY_V2: only manifest status `ok` is required, so low-coverage days (threshold 450) inside "
        "2023-10..11 are not excluded here, unlike v1's `has_gap`.",
        "- N is the same for O1-O5 unless an outcome is 0 (log undefined).",
        "- Part B: n/a = the 2025 median was 0 (nothing released above the threshold), so the % change is undefined.",
    ]
    (QA / "proxy_v2.md").write_text("\n".join(lines) + "\n")
    log.info("verdict %s; wrote reports/qa/proxy_v2.md", verdict)


if __name__ == "__main__":
    main()
