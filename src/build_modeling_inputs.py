"""Build panel_race_outcomes.parquet and race_pairs_us.csv (docs/DATA_PREP_TASK.md 3 and 4).

Same construction as src/proxy_v2.py: page_id joins, D0 = UTC race date, D1 = the day after, values
normalized per 1M en.wikipedia views of the same country on the same days. Group columns (Fri-Mon) and
`has_gap` are taken from panel_race_weekend, so they match the panels exactly.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import proxy_v2
from build_panel import model_window_flags
from common import PROCESSED, QA, REFERENCE, get_logger, load_articles, load_config, load_viewership, match_articles

log = get_logger("build_modeling_inputs")
GROUP_COLUMNS = {"casual": "casual_norm", "core": "core_norm", "control_sport": "control_sport_norm",
                 "control_motorsport": "control_motorsport_norm"}
OUTCOME_COLUMNS = [
    "race_id", "season", "round", "circuit_id", "race_date", "country_code",
    "O3_raw", "O3_norm", "O2_norm", "f1_total_raw", "f1_total_norm", *GROUP_COLUMNS.values(),
    "has_gap", "in_model_window", "is_reverse_treated", "is_treated", "post",
    "is_donor_auto", "is_donor_core", "is_donor_primary",
    "us_access_tier", "is_big_data_panel", "is_us_race", "is_sprint_weekend", "us_start_et",
]
TOLERANCE = 1e-9


def race_outcomes(cfg, races, articles, totals, pageviews, ok_days) -> pd.DataFrame:
    """O2 and O3 per country x race (D0 + D1)."""
    fo = int(articles.loc[articles["item_id"] == proxy_v2.FORMULA_ONE_QID, "page_id"].iloc[0])
    race_pages = articles[articles["entity_type"] == "race_year"].assign(
        season=lambda t: pd.to_numeric(t["season"], errors="coerce"),
        round=lambda t: pd.to_numeric(t["round"], errors="coerce")).dropna(subset=["season", "round"])
    page_of = {(int(a), int(b)): int(c) for a, b, c in zip(race_pages["season"], race_pages["round"],
                                                           race_pages["page_id"])}
    index = match_articles(pageviews, articles)  # page_id join, as in the panels
    pv = pageviews[index.notna()].groupby(["country_code", "date", "page_id"])["views"].sum()
    pv = pv.rename("views").reset_index()
    pv_fo = pv[pv["page_id"] == fo].set_index(["country_code", "date"])["views"]
    pv_race = pv.set_index(["country_code", "date", "page_id"])["views"]
    en = totals[totals["date"].isin(ok_days)][["country_code", "date", "views_en"]]

    rows = []
    for race in races.itertuples():
        d0 = race.race_date
        days = pd.DataFrame({"date": [d0, d0 + timedelta(days=1)]})
        grid = en.merge(days, on="date")  # country-days present in the data
        page = page_of.get((int(race.season), int(race.round)))
        key = list(zip(grid["country_code"], grid["date"]))
        fo_views = pv_fo.reindex(pd.MultiIndex.from_tuples(key)).fillna(0).to_numpy() if key else np.array([])
        if page is None:
            race_views = np.full(len(grid), np.nan)
        else:
            race_views = pv_race.reindex(pd.MultiIndex.from_tuples([(c, d, page) for c, d in key])) \
                .fillna(0).to_numpy() if key else np.array([])
        grid = grid.assign(race_views=race_views, fo_views=fo_views)
        agg = grid.groupby("country_code").agg(race=("race_views", "sum"), fo=("fo_views", "sum"),
                                               en=("views_en", "sum"))
        agg["race_id"] = race.race_id
        rows.append(agg.reset_index())
    out = pd.concat(rows, ignore_index=True)
    out["O3_raw"] = out["race"] + out["fo"]
    out["O3_norm"] = out["O3_raw"] / out["en"].replace(0, np.nan) * 1e6
    out["O2_norm"] = out["race"] / out["en"].replace(0, np.nan) * 1e6
    return out[["race_id", "country_code", "O3_raw", "O3_norm", "O2_norm"]]


def build_outcomes_panel(cfg) -> pd.DataFrame:
    articles = load_articles()
    manifest = pd.read_csv(PROCESSED / "pull_manifest.csv", dtype={"date": str, "status": str})
    ok_days = {date.fromisoformat(d) for d in manifest.loc[manifest["status"] == "ok", "date"]}
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    files = sorted((PROCESSED / "pageviews").glob("*.parquet"))
    pageviews = pd.concat([pq.read_table(f, columns=["date", "country_code", "page_id", "views"]).to_pandas()
                           for f in files], ignore_index=True)
    pageviews = pageviews[pageviews["date"].isin(ok_days)]

    races = pd.read_csv(REFERENCE / "races.csv")
    races = races[~races["is_cancelled"]].copy()
    races["race_date"] = pd.to_datetime(races["race_date"]).dt.date
    races["round"] = races["round"].astype(int)

    panel = pd.read_parquet(PROCESSED / "panel_race_weekend.parquet")
    weekend = panel[panel["window"] == "weekend"]
    base = weekend[weekend["article_group"] == "f1_total"][
        ["race_id", "country_code", "views_sum", "views_norm", "has_gap", "is_treated", "is_reverse_treated",
         "post", "is_donor_auto", "is_donor_core", "is_donor_primary"]].rename(
        columns={"views_sum": "f1_total_raw", "views_norm": "f1_total_norm"})
    for group, column in GROUP_COLUMNS.items():
        part = weekend[weekend["article_group"] == group][["race_id", "country_code", "views_norm"]]
        base = base.merge(part.rename(columns={"views_norm": column}), on=["race_id", "country_code"], how="left",
                          validate="1:1")
    outcomes = race_outcomes(cfg, races, articles, totals, pageviews, ok_days)
    df = base.merge(outcomes, on=["race_id", "country_code"], how="left", validate="1:1")
    attrs = races[["race_id", "season", "round", "circuit_id", "race_date", "us_access_tier",
                   "is_sprint_weekend", "us_start_et", "circuit_country"]]
    df = df.merge(attrs, on="race_id", how="left", validate="m:1")
    df["is_us_race"] = df.pop("circuit_country").isin(["USA", "United States"])
    viewership = load_viewership().astype({"season": "int64", "round": "int64"})
    big = viewership.set_index(["season", "round"])["is_big_data_panel"]
    df["is_big_data_panel"] = pd.Series(list(zip(df["season"], df["round"])), index=df.index).map(big) \
        .astype("boolean")
    df["is_reverse_treated"], df["in_model_window"] = model_window_flags(cfg, df["country_code"], df["race_date"])
    df["is_sprint_weekend"] = df["is_sprint_weekend"].astype(bool)
    return df[OUTCOME_COLUMNS].sort_values(["season", "round", "country_code"], ignore_index=True)


def check_against_proxy(df: pd.DataFrame) -> float:
    """US O3_norm for the proxy-v2 races must equal proxy_v2's own computation."""
    table, _ = proxy_v2.race_table(load_config())
    manifest = pd.read_csv(PROCESSED / "pull_manifest.csv", dtype={"date": str, "status": str})
    ok = {date.fromisoformat(d) for d in manifest.loc[manifest["status"] == "ok", "date"]}
    totals = pq.read_table(PROCESSED / "country_totals_daily.parquet").to_pandas()
    articles = load_articles()
    groups = articles["entity_type"].map(load_config()["article_groups"])
    ref, _ = proxy_v2.build_outcomes(table, proxy_v2.load_us_views(), totals[totals["country_code"] == "US"],
                                     ok, articles, groups)
    us = df[df["country_code"] == "US"].set_index("race_id")
    ref = ref.set_index("race_id")
    assert set(ref.index) <= set(us.index), "proxy races missing from panel_race_outcomes"
    diff = (us.loc[ref.index, "O3_norm"] - ref["O3_norm"]).abs()
    assert diff.notna().all(), "O3_norm missing for a proxy race"
    worst = float(diff.max())
    assert worst < TOLERANCE, f"O3_norm differs from proxy v2 by {worst}"
    print(f"O3 check passed: {len(ref)} US races, max abs difference {worst:.2e}")
    return worst


# ------------------------------------------------------------------ race pairs
def transition_label(old: str, new: str) -> str:
    kind = {"free_broadcast_abc": "abc", "cable_espn": "cable"}.get(old, old)
    target = {"free_broadcast_abc": "abc", "cable_espn": "cable", "paywalled": "paywall",
              "paid_simulcast": "paid_simulcast", "free_altcast_only": "free_altcast",
              "free_main_feed": "free_main"}[new]
    return f"{kind}_to_{target}"


def build_pairs(df: pd.DataFrame) -> pd.DataFrame:
    races = pd.read_csv(REFERENCE / "races.csv")
    races = races[~races["is_cancelled"]]
    gap = df[df["country_code"] == "US"].set_index("race_id")["has_gap"]
    rows = []
    for pair, (new_s, old_s) in {"2026v2025": (2026, 2025), "2025v2024": (2025, 2024)}.items():
        new, old = races[races["season"] == new_s], races[races["season"] == old_s]
        old_by_circuit = old.groupby("circuit_id")
        for r in new.itertuples():
            if r.circuit_id not in old_by_circuit.groups:
                log.info("%s: %s (%s) has no %d race at the circuit", pair, r.race_name, r.circuit_id, old_s)
                continue
            matches = old_by_circuit.get_group(r.circuit_id)
            if len(matches) != 1:
                raise SystemExit(f"{pair}: {r.circuit_id} appears {len(matches)} times in {old_s}")
            o = matches.iloc[0]
            rows.append({
                "pair": pair, "circuit_id": r.circuit_id, "race_name_new": r.race_name, "race_id_new": r.race_id,
                "race_id_old": o["race_id"], "us_access_tier_old": o["us_access_tier"],
                "us_access_tier_new": r.us_access_tier,
                "transition": transition_label(o["us_access_tier"], r.us_access_tier),
                "has_gap_any": bool(gap.get(r.race_id, True) or gap.get(o["race_id"], True)),
            })
    return pd.DataFrame(rows)


def main() -> None:
    cfg = load_config()
    df = build_outcomes_panel(cfg)
    check_against_proxy(df)
    path = PROCESSED / "panel_race_outcomes.parquet"
    df.to_parquet(path, index=False, compression="zstd")
    log.info("Wrote %s: %s rows x %d columns, %.1f MB", path.name, f"{len(df):,}", df.shape[1],
             path.stat().st_size / 1e6)
    pairs = build_pairs(df)
    pairs.to_csv(PROCESSED / "race_pairs_us.csv", index=False)
    log.info("Wrote race_pairs_us.csv: %d rows", len(pairs))
    for pair, part in pairs.groupby("pair", sort=False):
        print(f"\n{pair}: {len(part)} circuits")
        print(part["transition"].value_counts().to_string())


if __name__ == "__main__":
    main()
