"""Build panel_daily and panel_race_weekend (SPEC.md §7.3 and §7.4).

Zero versus missing:
- A country-date is present only if that day's file was ok and had rows for the country.
- Within a present country-date, a group with no released rows has views = 0. That means
  "nothing above the release threshold", not necessarily zero readers.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from common import (PROCESSED, QA, REFERENCE, get_logger, is_low_coverage, load_articles,
                    load_config, load_manual, match_articles, us_access_tier)

log = get_logger("build_panel")

POST_SEASON = 2026
F1_TOTAL = "f1_total"
EXCEPTION_COLUMNS = ["us_free_to_watch", "us_simulcast_partner", "us_tubi_altcast"]
TREATMENT_COLUMNS = ["broadcaster_primary", "access_type", "fta_races", "f1tv_pro_available",
                     "treatment_source_url", "treatment_notes"]
DAILY_COLUMNS = [
    "date", "country_code", "article_group", "views", "n_articles", "views_en_total", "views_norm",
    "is_treated", "is_reverse_treated", "in_model_window", "season",
    "days_to_nearest_race", "nearest_race_id", "us_access_tier", "has_gap",
]
SIZE_LIMIT_MB = 50


def load_pageviews() -> pd.DataFrame:
    files = sorted((PROCESSED / "pageviews").glob("*.parquet"))
    if not files:
        sys.exit("no pageview files: run `make pageviews` first")
    columns = ["date", "country_code", "page_id", "views"]
    return pd.concat([pq.read_table(f, columns=columns).to_pandas() for f in files], ignore_index=True)


def load_inputs():
    manifest = pd.read_csv(PROCESSED / "pull_manifest.csv", dtype={"date": str, "status": str})
    ok_days = {date.fromisoformat(d) for d in manifest.loc[manifest["status"] == "ok", "date"]}
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    totals = totals[totals["date"].isin(ok_days)]
    if absent := ok_days - set(totals["date"]):
        sys.exit(f"manifest says ok but no country totals for: {sorted(absent)[:10]}")
    races = pd.read_csv(REFERENCE / "races.csv", dtype={"race_id": str, "us_simulcast_partner": str})
    races["race_date"] = [date.fromisoformat(d) for d in races["race_date"]]
    return ok_days, totals, races[~races["is_cancelled"]].sort_values("race_date")


def article_groups(cfg: dict, articles: pd.DataFrame) -> pd.Series:
    """entity_type -> group from config, so the team can edit groups without rebuilding articles."""
    groups = articles["entity_type"].map(cfg["article_groups"])
    if groups.isna().any():
        unknown = sorted(set(articles.loc[groups.isna(), "entity_type"]))
        sys.exit(f"entity_type(s) missing from config.article_groups: {unknown}")
    if F1_TOTAL in set(groups):
        sys.exit(f"{F1_TOTAL} is computed; do not use it as a group name in config.article_groups")
    return groups


def model_window_flags(cfg, countries: pd.Series, dates: pd.Series) -> tuple[pd.Series, pd.Series]:
    """D6: (is_reverse_treated, in_model_window). A country with a model_start is out before it."""
    reverse = countries.isin(cfg["countries"].get("reverse_treated", []))
    inside = pd.Series(True, index=countries.index)
    for code, start in cfg["countries"].get("model_start", {}).items():
        inside &= ~((countries == code) & (pd.to_datetime(dates) < pd.Timestamp(start)))
    return reverse, inside


def build_daily(cfg, pageviews, articles, totals, races) -> pd.DataFrame:
    groups = article_groups(cfg, articles)
    index = match_articles(pageviews, articles)
    matched = pageviews[index.notna()].copy()
    matched["article"] = index[index.notna()].astype(int)
    matched["article_group"] = matched["article"].map(groups)
    log.info("%d of %d stored rows match an article (the rest are 'unassigned')",
             len(matched), len(pageviews))

    keys = ["date", "country_code"]
    f1 = matched[~matched["article_group"].str.startswith("control_")].assign(article_group=F1_TOTAL)
    agg = (pd.concat([matched, f1])
           .groupby([*keys, "article_group"], sort=False)
           .agg(views=("views", "sum"), n_articles=("article", "nunique"))
           .reset_index())

    names = pd.DataFrame({"article_group": sorted({*groups, *cfg["article_groups"].values(), F1_TOTAL})})
    grid = totals[[*keys, "views_en"]].rename(columns={"views_en": "views_en_total"}).merge(names, how="cross")
    daily = grid.merge(agg, on=[*keys, "article_group"], how="left", validate="1:1")
    daily[["views", "n_articles"]] = daily[["views", "n_articles"]].fillna(0).astype("int64")
    daily["views_norm"] = (daily["views"] / daily["views_en_total"].replace(0, np.nan)
                           * cfg["panel"]["views_scale"])
    daily["is_treated"] = daily["country_code"].isin(cfg["countries"]["treated"])
    daily["season"] = pd.to_datetime(daily["date"]).dt.year

    # Nearest race: days = race_date - date (positive means the race is still ahead).
    race_days = pd.to_datetime(races["race_date"]).to_numpy()
    days = pd.DataFrame({"date": sorted(set(daily["date"]))})
    delta = (race_days[None, :] - pd.to_datetime(days["date"]).to_numpy()[:, None]) // np.timedelta64(1, "D")
    # On a tie prefer the upcoming race.
    nearest = np.argmin(np.abs(delta) * 2 + (delta < 0), axis=1)
    days["days_to_nearest_race"] = delta[np.arange(len(days)), nearest]
    days["nearest_race_id"] = races["race_id"].to_numpy()[nearest]
    daily = daily.merge(days, on="date", how="left", validate="m:1")
    daily["is_reverse_treated"], daily["in_model_window"] = model_window_flags(
        cfg, daily["country_code"], daily["date"])
    daily["us_access_tier"] = daily["nearest_race_id"].map(
        dict(zip(races["race_id"], tier_for(races))))

    flags = daily[["date", "country_code"]].drop_duplicates()
    flags["has_gap"] = [is_low_coverage(cfg, d, c) for d, c in zip(flags["date"], flags["country_code"])]
    daily = daily.merge(flags, on=keys, how="left", validate="m:1")
    return daily[DAILY_COLUMNS].sort_values(["date", "country_code", "article_group"], ignore_index=True)


def tier_for(races) -> pd.Series:
    """US access tier per race, from the current manual exceptions (not the possibly stale races.csv)."""
    exceptions = load_manual("race_exceptions_manual.csv").astype({"season": "int64", "round": "int64"})
    base = races[["season", "round"]].astype("int64").merge(
        exceptions[["season", "round", *EXCEPTION_COLUMNS]], on=["season", "round"], how="left")
    return us_access_tier(base)


def race_windows(cfg, races, ok_days) -> pd.DataFrame:
    """One row per race x window x date, with the gap flags for that date."""
    treated = cfg["countries"]["treated"]
    rows = []
    for race in races.itertuples():
        for window in ("weekend", "baseline"):
            low, high = cfg["panel"][f"{window}_window_days"]
            for offset in range(low, high + 1):
                day = race.race_date + timedelta(days=offset)
                rows.append({
                    "race_id": race.race_id, "window": window, "date": day,
                    "not_ok": day not in ok_days,
                    # "XX" is no real country: this is the flag that applies to everyone.
                    "low_all": is_low_coverage(cfg, day, "XX"),
                    "low_treated": any(is_low_coverage(cfg, day, c) for c in treated),
                })
    return pd.DataFrame(rows)


def build_race_panel(cfg, daily, races, ok_days) -> pd.DataFrame:
    windows = race_windows(cfg, races, ok_days)
    info = windows.groupby(["race_id", "window"]).agg(
        n_days_expected=("date", "size"), not_ok=("not_ok", "any"),
        low_all=("low_all", "any"), low_treated=("low_treated", "any")).reset_index()

    joined = windows[["race_id", "window", "date"]].merge(
        daily[["date", "country_code", "article_group", "views", "views_en_total"]], on="date")
    keys = ["race_id", "window", "country_code", "article_group"]
    sums = joined.groupby(keys, sort=False).agg(
        views_sum=("views", "sum"), views_en_total_sum=("views_en_total", "sum"),
        n_days_observed=("date", "nunique")).reset_index()

    countries = pd.DataFrame({"country_code": sorted(daily["country_code"].unique())})
    names = pd.DataFrame({"article_group": sorted(daily["article_group"].unique())})
    panel = info.merge(countries, how="cross").merge(names, how="cross")
    panel = panel.merge(sums, on=keys, how="left", validate="1:1")
    panel["n_days_observed"] = panel["n_days_observed"].fillna(0).astype("int64")
    # No observed day -> sums stay null (unknown), not zero.
    panel[["views_sum", "views_en_total_sum"]] = panel[["views_sum", "views_en_total_sum"]].astype("Int64")
    panel["views_norm"] = (panel["views_sum"].astype("float64")
                           / panel["views_en_total_sum"].astype("float64").replace(0, np.nan)
                           * cfg["panel"]["views_scale"])
    treated = panel["country_code"].isin(cfg["countries"]["treated"])
    panel["has_gap"] = panel["not_ok"] | panel["low_all"] | (treated & panel["low_treated"])
    panel["is_treated"] = treated
    return panel.drop(columns=["not_ok", "low_all", "low_treated"])


def donor_eligibility(cfg, panel, races, totals) -> pd.DataFrame:
    start, end = (date.fromisoformat(d) for d in cfg["panel"]["pre_period"])
    pre = set(races.loc[races["race_date"].between(start, end), "race_id"])
    rows = panel[(panel["window"] == "weekend") & (panel["article_group"] == F1_TOTAL)
                 & panel["race_id"].isin(pre)]
    seen = rows.assign(positive=rows["views_sum"].fillna(0) > 0).groupby("country_code")["positive"].sum()
    names = totals.groupby("country_code")["country"].last()
    table = pd.DataFrame({"country_code": seen.index, "country": names.reindex(seen.index).to_numpy(),
                          "n_pre_weekends": len(pre), "n_weekends_with_views": seen.to_numpy()})
    table["coverage"] = table["n_weekends_with_views"] / len(pre) if pre else np.nan
    table["is_treated"] = table["country_code"].isin(cfg["countries"]["treated"])
    table["is_donor_core"] = table["country_code"].isin(cfg["countries"]["core_donors"])
    table["is_donor_auto"] = (~table["is_treated"]
                              & (table["coverage"] >= cfg["countries"]["auto_donor_min_coverage"]))
    # D6: a country modeled only from model_start cannot be a donor over a period that includes earlier dates.
    for code, model_start in cfg["countries"].get("model_start", {}).items():
        if start < date.fromisoformat(model_start):
            table.loc[table["country_code"] == code, ["is_donor_core", "is_donor_auto"]] = False
    return add_primary(cfg, table)


def add_primary(cfg, table: pd.DataFrame) -> pd.DataFrame:
    """is_donor_primary = auto donor with no home driver in 2025 and 2026, and not India (docs/DATA_PREP_TASK.md 2)."""
    home = pd.read_csv(REFERENCE / "home_drivers.csv", keep_default_na=False, na_values=[""])
    for season in (2025, 2026):
        codes = set(home.loc[(home["season"] == season) & home["has_home_driver"].astype(bool), "country_code"])
        table[f"has_home_driver_{season}"] = table["country_code"].isin(codes)
    table["is_donor_primary"] = (table["is_donor_auto"] & ~table["has_home_driver_2025"]
                                 & ~table["has_home_driver_2026"]
                                 & ~table["country_code"].isin(cfg["countries"].get("reverse_treated", [])))
    return table.sort_values(["coverage", "country_code"], ascending=[False, True], ignore_index=True)


def race_attributes(races) -> pd.DataFrame:
    """Race-level columns: calendar, controls and US exceptions."""
    controls_path = REFERENCE / "race_controls.csv"
    if not controls_path.exists():
        sys.exit("race_controls.csv not found: run `make controls` first")
    controls = pd.read_csv(controls_path, dtype={"race_id": str, "winner_driver_id": str,
                                                 "winner_constructor_id": str, "pole_driver_id": str})
    controls = controls.astype({"n_finishers": "Int64", "n_dnf": "Int64"})
    # Read exceptions from the manual file so edits apply without rebuilding the calendar.
    exceptions = load_manual("race_exceptions_manual.csv")
    base = races[["race_id", "season", "round", "race_name", "race_date", "is_sprint_weekend"]].copy()
    base = base.astype({"season": "int64", "round": "int64", "is_sprint_weekend": "boolean"})
    known = set(zip(base["season"], base["round"]))
    if unknown := [k for k in zip(exceptions["season"], exceptions["round"]) if k not in known]:
        sys.exit(f"race_exceptions_manual.csv: (season, round) not in the calendar: {unknown}")
    base = base.merge(controls, on="race_id", how="left", validate="1:1")
    out = base.merge(exceptions.astype({"season": "int64", "round": "int64"})[
        ["season", "round", *EXCEPTION_COLUMNS]], on=["season", "round"], how="left", validate="1:1")
    out["us_access_tier"] = us_access_tier(out)
    return out


def write_parquet(df: pd.DataFrame, name: str) -> None:
    path = PROCESSED / name
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, index=False, compression="zstd")
    tmp.replace(path)
    size = path.stat().st_size / 1e6
    log.info("Wrote %s: %s rows, %.1f MB", name, f"{len(df):,}", size)
    if size > SIZE_LIMIT_MB:
        sys.exit(f"{name} is over the {SIZE_LIMIT_MB} MB commit limit (SPEC §3): split it before committing")


def main() -> None:
    cfg = load_config()
    treatment = load_manual("treatment_manual.csv")  # validate before the slow part
    treatment = treatment.rename(columns={"source_url": "treatment_source_url", "notes": "treatment_notes"})
    articles = load_articles()
    ok_days, totals, races = load_inputs()
    pageviews = load_pageviews()
    pageviews = pageviews[pageviews["date"].isin(ok_days)]

    daily = build_daily(cfg, pageviews, articles, totals, races)
    panel = build_race_panel(cfg, daily, races, ok_days)
    eligibility = donor_eligibility(cfg, panel, races, totals)
    daily["is_donor_primary"] = daily["country_code"].isin(
        eligibility.loc[eligibility["is_donor_primary"], "country_code"])
    daily.insert(daily.columns.get_loc("in_model_window") + 1, "is_donor_primary", daily.pop("is_donor_primary"))

    attributes = race_attributes(races)
    panel = panel.merge(attributes, on="race_id", how="left", validate="m:1")
    panel["post"] = panel["season"] == POST_SEASON
    panel["is_donor_core"] = panel["country_code"].isin(
        eligibility.loc[eligibility["is_donor_core"], "country_code"])
    panel["is_donor_auto"] = panel["country_code"].isin(
        eligibility.loc[eligibility["is_donor_auto"], "country_code"])
    panel["is_donor_primary"] = panel["country_code"].isin(
        eligibility.loc[eligibility["is_donor_primary"], "country_code"])
    panel = panel.merge(treatment.astype({"season": "int64"}), on=["country_code", "season"],
                        how="left", validate="m:1")

    panel["is_reverse_treated"], panel["in_model_window"] = model_window_flags(
        cfg, panel["country_code"], panel["race_date"])
    first = [
        "race_id", "season", "round", "country_code", "article_group", "window", "views_sum",
        "views_en_total_sum", "views_norm", "n_days_expected", "n_days_observed", "has_gap",
        "is_treated", "is_reverse_treated", "in_model_window", "us_access_tier", "post",
        "is_donor_core", "is_donor_auto", "is_donor_primary", *TREATMENT_COLUMNS,
    ]
    panel = panel[first + [c for c in panel.columns if c not in first]]
    panel = panel.sort_values(["season", "round", "country_code", "article_group", "window"],
                              ignore_index=True)

    write_parquet(daily, "panel_daily.parquet")
    write_parquet(panel, "panel_race_weekend.parquet")
    QA.mkdir(parents=True, exist_ok=True)
    eligibility.to_csv(QA / "donor_eligibility.csv", index=False)
    auto = eligibility[eligibility["is_donor_auto"]]
    auto[["country_code", "country", "coverage", "has_home_driver_2025", "has_home_driver_2026",
          "is_donor_primary"]].to_csv(QA / "donor_primary.csv", index=False)
    log.info("is_donor_primary: %d of %d auto donors", eligibility["is_donor_primary"].sum(), len(auto))
    log.info("Donors: %d countries pass the %.0f%% coverage rule", eligibility["is_donor_auto"].sum(),
             100 * cfg["countries"]["auto_donor_min_coverage"])


if __name__ == "__main__":
    main()
