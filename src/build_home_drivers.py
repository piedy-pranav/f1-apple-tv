"""Build data/reference/home_drivers.csv: which countries had a driver in each season (docs/DATA_PREP_TASK.md 1).

A driver counts for a season if they started at least one race that season (results.json), so reserve and
test drivers are not included. Nationality comes from drivers.json and is mapped to an ISO-2 code with the
explicit table below; an unmapped nationality stops the build.
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from common import REFERENCE, CachedClient, get_logger, jolpica_pages, load_config

log = get_logger("build_home_drivers")

# Jolpica nationality (the demonym Jolpica uses) -> ISO-2 country code. Extend on failure; never guess.
NATIONALITY_TO_ISO = {
    "American": "US", "Argentine": "AR", "Australian": "AU", "Austrian": "AT", "Belgian": "BE",
    "Brazilian": "BR", "British": "GB", "Canadian": "CA", "Chinese": "CN", "Colombian": "CO",
    "Danish": "DK", "Dutch": "NL", "Estonian": "EE", "Finnish": "FI", "French": "FR", "German": "DE",
    "Indian": "IN", "Italian": "IT", "Japanese": "JP", "Mexican": "MX", "Monegasque": "MC",
    "New Zealander": "NZ", "Polish": "PL", "Russian": "RU", "Spanish": "ES", "Swedish": "SE",
    "Swiss": "CH", "Thai": "TH",
}
NOT_STARTED = {"W", "F"}  # positionText: withdrew / failed to qualify (same rule as build_race_controls)
COLUMNS = ["country_code", "season", "n_drivers", "driver_ids", "has_home_driver"]


def has_data(payload) -> bool:
    return int(payload["MRData"]["total"]) > 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="ignore cached API responses")
    args = parser.parse_args()
    cfg = load_config()
    client = CachedClient(cfg, "jolpica", min_interval=0.5, refresh=args.refresh)

    rows = []
    for season in cfg["seasons"]:
        drivers = {d["driverId"]: d for p in jolpica_pages(client, f"{season}/drivers.json", cache_if=has_data)
                   for d in p["DriverTable"]["Drivers"]}
        # The running season grows every race week, so do not cache its results.
        cache_if = has_data if season < max(cfg["seasons"]) else (lambda payload: False)
        started = {r["Driver"]["driverId"]
                   for p in jolpica_pages(client, f"{season}/results.json", cache_if=cache_if)
                   for race in p["RaceTable"]["Races"] for r in race["Results"]
                   if r["positionText"] not in NOT_STARTED}
        unknown = sorted(started - set(drivers))
        if unknown:
            sys.exit(f"{season}: drivers in results but not in drivers.json: {unknown}")
        missing = sorted({drivers[d]["nationality"] for d in started} - set(NATIONALITY_TO_ISO))
        if missing:
            sys.exit(f"{season}: nationality not in NATIONALITY_TO_ISO: {missing}; add it explicitly")
        by_country: dict[str, list[str]] = {}
        for driver_id in sorted(started):
            by_country.setdefault(NATIONALITY_TO_ISO[drivers[driver_id]["nationality"]], []).append(driver_id)
        for code, ids in sorted(by_country.items()):
            rows.append({"country_code": code, "season": season, "n_drivers": len(ids),
                         "driver_ids": ";".join(ids), "has_home_driver": True})
        log.info("%d: %d drivers started a race, from %d countries", season, len(started), len(by_country))

    df = pd.DataFrame(rows, columns=COLUMNS).sort_values(["season", "country_code"], ignore_index=True)
    df.to_csv(REFERENCE / "home_drivers.csv", index=False)
    log.info("Wrote %d rows", len(df))
    for season in (2025, 2026):
        part = df[(df["season"] == season) & df["has_home_driver"]]
        print(f"\n{season}: countries with a home driver ({len(part)})")
        print(part[["country_code", "n_drivers", "driver_ids"]].to_string(index=False))


if __name__ == "__main__":
    main()
