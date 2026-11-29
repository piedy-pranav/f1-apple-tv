"""Build data/reference/race_controls.csv: race competitiveness (SPEC.md §7.2)."""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from common import REFERENCE, CachedClient, get_logger, jolpica_pages, load_config

log = get_logger("build_race_controls")

COLUMNS = [
    "race_id", "winner_driver_id", "winner_constructor_id", "pole_driver_id", "winning_margin_s",
    "title_gap_pts_before", "n_finishers", "n_dnf", "is_season_finale",
]
RUNNING_AT_END = {"Finished", "Lapped"}


def has_data(payload) -> bool:
    """Do not cache a response for results that are not published yet."""
    return int(payload["MRData"]["total"]) > 0


def result_stats(results: list[dict]) -> dict:
    by_position = {int(r["position"]): r for r in results}
    winner, second = by_position[1], by_position.get(2)
    margin = None
    # A lapped P2 has a total time over fewer laps, which is not comparable.
    if second and second["laps"] == winner["laps"] and "Time" in second and "Time" in winner:
        margin = (int(second["Time"]["millis"]) - int(winner["Time"]["millis"])) / 1000
    pole = [r for r in results if r["grid"] == "1"]
    finishers = dnf = 0
    for r in results:
        if r["positionText"] in ("W", "F") or r["positionText"] == "D" or r["status"] == "Disqualified":
            continue  # did not start / disqualified: neither
        if r["positionText"] == "R" or r["status"] not in RUNNING_AT_END:
            dnf += 1
        else:
            finishers += 1
    return {
        "winner_driver_id": winner["Driver"]["driverId"],
        "winner_constructor_id": winner["Constructor"]["constructorId"],
        "pole_driver_id": pole[0]["Driver"]["driverId"] if len(pole) == 1 else None,
        "winning_margin_s": margin, "n_finishers": finishers, "n_dnf": dnf,
    }


def title_gap(client: CachedClient, season: int, round_: int) -> float | None:
    """Points of the leader minus P2 after the previous round."""
    if round_ <= 1:
        return None
    lists = [s for p in jolpica_pages(client, f"{season}/{round_ - 1}/driverStandings.json", cache_if=has_data)
             for s in p["StandingsTable"]["StandingsLists"]]
    if not lists:
        return None
    if int(lists[0]["round"]) != round_ - 1:
        sys.exit(f"{season} R{round_}: asked for standings after round {round_ - 1}, got {lists[0]['round']}")
    points = sorted((float(d["points"]) for s in lists for d in s["DriverStandings"]), reverse=True)
    return points[0] - points[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="ignore cached API responses")
    args = parser.parse_args()
    cfg = load_config()
    client = CachedClient(cfg, "jolpica", min_interval=0.5, refresh=args.refresh)

    races_path = REFERENCE / "races.csv"
    if not races_path.exists():
        sys.exit("races.csv not found: run `make races` first")
    races = pd.read_csv(races_path)
    races = races[~races["is_cancelled"]]
    finale = races.groupby("season")["round"].max().astype(int).to_dict()

    rows, pending = [], []
    for race in races.itertuples():
        season, round_ = int(race.season), int(race.round)
        found = [r for p in jolpica_pages(client, f"{season}/{round_}/results.json", cache_if=has_data)
                 for r in p["RaceTable"]["Races"]]
        row = {"race_id": race.race_id, "is_season_finale": round_ == finale[season]}
        if found:
            if int(found[0]["round"]) != round_:
                sys.exit(f"{race.race_id}: results are for round {found[0]['round']}")
            row.update(result_stats([x for r in found for x in r["Results"]]))
            row["title_gap_pts_before"] = title_gap(client, season, round_)
        else:
            pending.append(race.race_id)
        rows.append(row)

    df = pd.DataFrame(rows, columns=COLUMNS).astype({"n_finishers": "Int64", "n_dnf": "Int64"})
    df.to_csv(REFERENCE / "race_controls.csv", index=False)
    log.info("Wrote %d rows; no results yet for: %s", len(df), pending or "none")


if __name__ == "__main__":
    main()
