"""Build data/reference/races.csv: the race calendar (SPEC.md §7.1)."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from common import (QA, REFERENCE, CachedClient, get_logger, jolpica_pages, load_config,
                    load_manual, us_access_tier)

log = get_logger("build_races")

OPENF1 = "https://api.openf1.org/v1"
EASTERN, PACIFIC = ZoneInfo("America/New_York"), ZoneInfo("America/Los_Angeles")
EXCEPTION_COLUMNS = ["us_free_to_watch", "us_simulcast_partner", "us_tubi_altcast"]
COLUMNS = [
    "race_id", "season", "round", "race_name", "circuit_id", "circuit_country", "race_date",
    "race_start_utc", "start_source", "us_start_et", "us_start_pt", "is_sprint_weekend",
    "is_cancelled", "openf1_meeting_key", "openf1_session_key", "jolpica_url", *EXCEPTION_COLUMNS,
    "us_access_tier",
]
OPENF1_FIELDS = {"date_start", "meeting_key", "session_key", "is_cancelled", "country_name",
                 "location", "circuit_key"}


def parse_utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def times(start: datetime) -> dict:
    return {
        "race_date": start.date().isoformat(),
        "race_start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "us_start_et": start.astimezone(EASTERN).isoformat(timespec="minutes"),
        "us_start_pt": start.astimezone(PACIFIC).isoformat(timespec="minutes"),
    }


def season_rows(season: int, jolpica: CachedClient, openf1: CachedClient):
    races = [r for p in jolpica_pages(jolpica, f"{season}/races.json") for r in p["RaceTable"]["Races"]]
    sessions = openf1.get_json(f"{OPENF1}/sessions", {"year": season, "session_name": "Race"})
    for s in sessions:
        if missing := OPENF1_FIELDS - set(s):
            sys.exit(f"OpenF1 session is missing field(s) {sorted(missing)}: {s}")

    rows, conflicts, used, circuits = [], [], set(), {}
    for race in races:
        round_ = int(race["round"])
        race_id = f"{season}_{round_:02d}"
        jolpica_date = datetime.fromisoformat(race["date"]).date()
        jolpica_start = parse_utc(f"{race['date']}T{race['time']}") if race.get("time") else None
        near = [s for s in sessions
                if not s["is_cancelled"] and abs((parse_utc(s["date_start"]).date() - jolpica_date).days) <= 1]
        if len(near) > 1:
            sys.exit(f"{race_id}: several OpenF1 sessions within 1 day: {near}")
        session = near[0] if near else None

        if session:
            if session["session_key"] in used:
                sys.exit(f"{race_id}: OpenF1 session {session['session_key']} matched twice")
            used.add(session["session_key"])
            openf1_start = parse_utc(session["date_start"])
            agree = openf1_start == jolpica_start
            start, source = openf1_start, "both" if agree else "openf1"
            circuits[session["circuit_key"]] = (race["Circuit"]["circuitId"],
                                                race["Circuit"]["Location"]["country"])
            if not agree:
                conflicts.append({
                    "race_id": race_id, "season": season, "round": round_, "race_name": race["raceName"],
                    "jolpica_start_utc": jolpica_start.isoformat() if jolpica_start else "",
                    "openf1_start_utc": openf1_start.isoformat(),
                    "diff_minutes": (openf1_start - jolpica_start).total_seconds() / 60
                    if jolpica_start else None,
                    "used": "openf1",
                })
        elif jolpica_start:
            log.warning("%s %s: no OpenF1 session within 1 day; using Jolpica", race_id, race["raceName"])
            start, source = jolpica_start, "jolpica"
        else:
            sys.exit(f"{race_id}: no start time in either source")

        rows.append({
            "race_id": race_id, "season": season, "round": round_, "race_name": race["raceName"],
            "circuit_id": race["Circuit"]["circuitId"],
            "circuit_country": race["Circuit"]["Location"]["country"],
            **times(start), "start_source": source, "is_sprint_weekend": "Sprint" in race,
            "is_cancelled": False,
            "openf1_meeting_key": session["meeting_key"] if session else None,
            "openf1_session_key": session["session_key"] if session else None,
            "jolpica_url": race.get("url", ""),
        })

    unmatched = [s for s in sessions if s["session_key"] not in used]
    if unexpected := [s for s in unmatched if not s["is_cancelled"]]:
        sys.exit(f"{season}: OpenF1 races with no Jolpica match: {unexpected}")
    for n, s in enumerate(sorted(unmatched, key=lambda s: s["date_start"]), start=1):
        meeting = openf1.get_json(f"{OPENF1}/meetings", {"meeting_key": s["meeting_key"]})
        if len(meeting) != 1:
            sys.exit(f"OpenF1 meeting {s['meeting_key']}: expected one record, got {meeting}")
        circuit_id, country = circuits.get(s["circuit_key"], (None, None))
        rows.append({
            "race_id": f"{season}_C{n}", "season": season, "round": None,
            "race_name": meeting[0]["meeting_name"], "circuit_id": circuit_id,
            "circuit_country": country, **times(parse_utc(s["date_start"])), "start_source": "openf1",
            "is_sprint_weekend": None, "is_cancelled": True,
            "openf1_meeting_key": s["meeting_key"], "openf1_session_key": s["session_key"],
            "jolpica_url": None,
        })
    # Cancelled races may use a circuit that only appears in another season.
    for row in rows:
        row["_circuit_key"] = next((s["circuit_key"] for s in sessions
                                    if s["session_key"] == row["openf1_session_key"]), None)
    return rows, conflicts, circuits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="ignore cached API responses")
    args = parser.parse_args()
    cfg = load_config()
    jolpica = CachedClient(cfg, "jolpica", min_interval=0.5, refresh=args.refresh)
    openf1 = CachedClient(cfg, "openf1", min_interval=0.5, refresh=args.refresh)
    exceptions = load_manual("race_exceptions_manual.csv")  # validate before any download

    rows, conflicts, circuits = [], [], {}
    for season in cfg["seasons"]:
        season_result = season_rows(season, jolpica, openf1)
        rows += season_result[0]
        conflicts += season_result[1]
        circuits.update(season_result[2])
    for row in rows:
        key = row.pop("_circuit_key")
        if row["is_cancelled"] and row["circuit_id"] is None and key in circuits:
            row["circuit_id"], row["circuit_country"] = circuits[key]

    df = pd.DataFrame(rows).astype({
        "season": "int64", "round": "Int64", "openf1_meeting_key": "Int64",
        "openf1_session_key": "Int64", "is_sprint_weekend": "boolean",
    })
    keys = set(zip(df.loc[~df["is_cancelled"], "season"], df.loc[~df["is_cancelled"], "round"]))
    unknown = [k for k in zip(exceptions["season"], exceptions["round"]) if k not in keys]
    if unknown:
        sys.exit(f"race_exceptions_manual.csv: (season, round) not in the calendar: {unknown}")
    df = df.merge(exceptions.astype({"season": "int64"})[["season", "round", *EXCEPTION_COLUMNS]],
                  on=["season", "round"], how="left")
    df["us_access_tier"] = us_access_tier(df).where(~df["is_cancelled"], None)
    df = df[COLUMNS].sort_values(["race_start_utc"]).reset_index(drop=True)
    if df["race_id"].duplicated().any():
        sys.exit("duplicate race_id")

    REFERENCE.mkdir(parents=True, exist_ok=True)
    QA.mkdir(parents=True, exist_ok=True)
    df.to_csv(REFERENCE / "races.csv", index=False)
    pd.DataFrame(conflicts, columns=[
        "race_id", "season", "round", "race_name", "jolpica_start_utc", "openf1_start_utc",
        "diff_minutes", "used",
    ]).to_csv(QA / "race_time_conflicts.csv", index=False)
    log.info("Wrote %d races (%d cancelled); %d time conflicts", len(df), df["is_cancelled"].sum(),
             len(conflicts))
    log.info("Races held per season: %s", df[~df["is_cancelled"]].groupby("season").size().to_dict())


if __name__ == "__main__":
    main()
