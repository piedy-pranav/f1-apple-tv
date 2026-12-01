"""Build data/reference/articles.csv: the article universe (SPEC.md §5)."""
from __future__ import annotations

import argparse
import sys
from urllib.parse import unquote, urlsplit

import pandas as pd

from common import QA, REFERENCE, CachedClient, get_logger, jolpica_pages, load_config

log = get_logger("build_articles")

MEDIAWIKI_API = "https://en.wikipedia.org/w/api.php"
US_COUNTRY_NAMES = {"USA", "United States"}
US_TEAM_IDS = {"cadillac", "haas"}  # US-based teams (Haas F1 Team, Cadillac)
# When several candidates resolve to one page, the earliest type here names the row
# (manual rows always beat Jolpica rows). E.g. the Las Vegas "circuit" URL is the
# Las Vegas Grand Prix page, so it is kept as race_generic.
JOLPICA_PRECEDENCE = ["race_year", "race_generic", "season", "driver", "team", "circuit"]
OUTPUT_COLUMNS = [
    "item_id", "page_id", "title", "input_title", "entity_type", "article_group",
    "season", "round", "source", "is_us_specific", "seasons_present",
]


def title_from_url(url: str) -> str | None:
    """en.wikipedia URL -> page title, without URL-encoding or fragment."""
    parts = urlsplit(url or "")
    if parts.netloc != "en.wikipedia.org" or not parts.path.startswith("/wiki/"):
        return None
    return unquote(parts.path[len("/wiki/"):]).replace(" ", "_") or None


def candidate(title, entity_type, source="jolpica", season=None, round_=None, is_us=False, ref=""):
    return {
        "input_title": title, "entity_type": entity_type, "source": source,
        "season": season, "round": round_, "is_us_specific": is_us, "ref": ref,
    }


def jolpica_candidates(client: CachedClient, seasons: list[int]) -> tuple[list[dict], list[dict]]:
    found: list[dict] = []
    unusable: list[dict] = []

    def add_url(row, entity_type, season, ref, round_=None, is_us=False):
        title = title_from_url(row.get("url", ""))
        if title:
            found.append(candidate(title, entity_type, season=season, round_=round_, is_us=is_us, ref=ref))
        else:
            reason = "no_url_in_jolpica" if not row.get("url") else "url_not_en_wikipedia"
            bad = candidate(row.get("url", ""), entity_type, season=season, round_=round_, ref=ref)
            unusable.append({**bad, "reason": reason, "detail": ""})

    def rows(season, endpoint, table, key):
        return [r for page in jolpica_pages(client, f"{season}/{endpoint}.json") for r in page[table][key]]

    for season in seasons:
        for race in rows(season, "races", "RaceTable", "Races"):
            is_us = race["Circuit"]["Location"]["country"] in US_COUNTRY_NAMES
            round_ = int(race["round"])
            ref = f"{season} R{round_} {race['raceName']}"
            add_url(race, "race_year", season, ref, round_=round_, is_us=is_us)
            found.append(candidate(race["raceName"].replace(" ", "_"), "race_generic",
                                   season=season, round_=round_, is_us=is_us, ref=ref))
        for d in rows(season, "drivers", "DriverTable", "Drivers"):
            add_url(d, "driver", season, f"{d['givenName']} {d['familyName']} ({d['driverId']})",
                    is_us=d.get("nationality") == "American")
        for c in rows(season, "constructors", "ConstructorTable", "Constructors"):
            add_url(c, "team", season, c["constructorId"], is_us=c["constructorId"] in US_TEAM_IDS)
        for c in rows(season, "circuits", "CircuitTable", "Circuits"):
            add_url(c, "circuit", season, c["circuitId"],
                    is_us=c["Location"]["country"] in US_COUNTRY_NAMES)
        found.append(candidate(f"{season}_Formula_One_World_Championship", "season",
                               season=season, ref=str(season)))
    return found, unusable


def manual_candidates(article_groups: dict) -> list[dict]:
    path = REFERENCE / "articles_manual.csv"
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = {"title", "entity_type"} - set(df.columns)
    if missing:
        sys.exit(f"{path.name}: missing column(s) {sorted(missing)}")
    df["title"] = df["title"].str.strip().str.replace(" ", "_")
    df["entity_type"] = df["entity_type"].str.strip()
    if (df["title"] == "").any():
        sys.exit(f"{path.name}: blank title")
    dupes = df.loc[df["title"].duplicated(), "title"].tolist()
    if dupes:
        sys.exit(f"{path.name}: duplicate title(s) {dupes}")
    unknown = sorted(set(df["entity_type"]) - set(article_groups))
    if unknown:
        sys.exit(f"{path.name}: entity_type(s) not in config.article_groups: {unknown}")
    return [
        candidate(r.title, r.entity_type, source="manual",
                  is_us=r.title.startswith("Cadillac"), ref="articles_manual.csv")
        for r in df.itertuples()
    ]


def resolve_titles(client: CachedClient, titles: list[str]) -> dict[str, dict]:
    """input title -> {status, page_id, title, item_id, redirected, fragment}."""
    resolved: dict[str, dict] = {}
    for start in range(0, len(titles), 50):
        batch = titles[start:start + 50]
        params = {
            "action": "query", "format": "json", "redirects": 1,
            "prop": "pageprops", "ppprop": "wikibase_item", "titles": "|".join(batch),
        }
        normalized, redirects, pages, cont = {}, {}, {}, {}
        while True:
            payload = client.get_json(MEDIAWIKI_API, {**params, **cont})
            if "error" in payload or "query" not in payload:
                sys.exit(f"MediaWiki API returned an unexpected response: {payload}")
            query = payload["query"]
            normalized.update({n["from"]: n["to"] for n in query.get("normalized", [])})
            redirects.update({r["from"]: r for r in query.get("redirects", [])})
            for page in query.get("pages", {}).values():
                merged = pages.setdefault(page["title"], {})
                merged.update(page)
            if "continue" not in payload:
                break
            cont = payload["continue"]

        for title in batch:
            current = normalized.get(title, title.replace("_", " "))
            seen, fragment = set(), ""
            while current in redirects and current not in seen:
                seen.add(current)
                fragment = redirects[current].get("tofragment", fragment)
                current = redirects[current]["to"]
            page = pages.get(current)
            if page is None or "missing" in page or "invalid" in page:
                resolved[title] = {"status": "missing"}
                continue
            resolved[title] = {
                "status": "ok",
                "page_id": int(page["pageid"]),
                "title": page["title"].replace(" ", "_"),
                "item_id": page.get("pageprops", {}).get("wikibase_item", ""),
                "redirected": bool(seen),
                "fragment": fragment,
            }
    return resolved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="ignore cached API responses")
    args = parser.parse_args()
    cfg = load_config()
    groups = cfg["article_groups"]

    jolpica = CachedClient(cfg, "jolpica", min_interval=0.35, refresh=args.refresh)
    wiki = CachedClient(cfg, "mediawiki", min_interval=0.3, refresh=args.refresh)

    candidates, unresolved = jolpica_candidates(jolpica, cfg["seasons"])
    candidates += manual_candidates(groups)
    log.info("%d candidates (%d without a usable URL)", len(candidates), len(unresolved))

    resolution = resolve_titles(wiki, sorted({c["input_title"] for c in candidates}))

    allowed_sections = set(cfg["articles"]["allowed_section_redirects"])
    matched, redirects = [], []
    for c in candidates:
        r = resolution[c["input_title"]]
        if r["status"] != "ok":
            unresolved.append({**c, "reason": "page_missing", "detail": ""})
            continue
        if r["fragment"] and c["input_title"] not in allowed_sections:
            # A section redirect means the entity has no article of its own.
            unresolved.append({**c, "reason": "redirect_to_section",
                               "detail": f"{r['title']}#{r['fragment']}"})
            continue
        matched.append({**c, **r})
        if r["redirected"]:
            redirects.append({
                "input_title": c["input_title"], "resolved_title": r["title"],
                "section": r["fragment"], "entity_type": c["entity_type"], "ref": c["ref"],
            })

    df = pd.DataFrame(matched)
    # Join key: QID, falling back to page_id.
    df["key"] = df["item_id"].where(df["item_id"] != "", "page:" + df["page_id"].astype(str))
    rank = {t: i + 1 for i, t in enumerate(JOLPICA_PRECEDENCE)}
    df["rank"] = [0 if s == "manual" else rank[t] for s, t in zip(df["source"], df["entity_type"])]
    df = df.sort_values(["key", "rank", "redirected", "season", "round", "input_title"])

    rows, conflicts = [], []
    for _, group in df.groupby("key", sort=False):
        first = group.iloc[0]
        entity_type = first["entity_type"]
        if group["entity_type"].nunique() > 1:
            conflicts.append({
                "title": first["title"], "kept_entity_type": entity_type,
                "all_entity_types": ";".join(sorted(set(group["entity_type"]))),
                "refs": " | ".join(sorted(set(group["ref"]))),
            })
        # Manual rows carry no season/round; take them from a Jolpica candidate of the same type.
        dated = group[(group["entity_type"] == entity_type) & group["season"].notna()]
        scoped = entity_type in ("race_year", "season") and not dated.empty
        seasons = sorted({int(s) for s in group["season"].dropna()})
        rows.append({
            "item_id": first["item_id"], "page_id": first["page_id"], "title": first["title"],
            "input_title": first["input_title"], "entity_type": entity_type,
            "article_group": groups[entity_type],
            "season": int(dated.iloc[0]["season"]) if scoped else None,
            "round": int(dated.iloc[0]["round"]) if scoped and entity_type == "race_year" else None,
            "source": first["source"], "is_us_specific": bool(group["is_us_specific"].any()),
            "seasons_present": ";".join(map(str, seasons)),
        })

    out = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    out = out.astype({"season": "Int64", "round": "Int64"})
    out = out.sort_values(["entity_type", "title"]).reset_index(drop=True)
    if out["page_id"].duplicated().any():
        sys.exit(f"Duplicate page_id: {out[out['page_id'].duplicated(keep=False)]}")

    QA.mkdir(parents=True, exist_ok=True)
    REFERENCE.mkdir(parents=True, exist_ok=True)
    out.to_csv(REFERENCE / "articles.csv", index=False)
    write_report(QA / "unresolved_titles.csv", unresolved,
                 ["input_title", "entity_type", "source", "season", "round", "reason", "detail", "ref"])
    write_report(QA / "title_redirects.csv", redirects,
                 ["input_title", "resolved_title", "section", "entity_type", "ref"])
    write_report(QA / "article_type_conflicts.csv", conflicts,
                 ["title", "kept_entity_type", "all_entity_types", "refs"])

    f1 = out[out["title"] == "Formula_One"]
    if f1.empty or f1.iloc[0]["item_id"] != "Q1968":
        sys.exit(f"CHECK FAILED: Formula_One must resolve to Q1968, got:\n{f1}")

    log.info("Wrote %d articles; %d unresolved; %d redirected candidates; %d type conflicts",
             len(out), len(unresolved), len(redirects), len(conflicts))
    log.info("By entity_type: %s", out["entity_type"].value_counts().to_dict())
    log.info("Rows without a QID: %d", (out["item_id"] == "").sum())
    log.info("Check passed: Formula_One -> Q1968")
    log.info("10 random rows (title -> QID):")
    for r in out.sample(10).itertuples():
        log.info("  %-55s %-12s %s", r.title, r.item_id or "(no QID)", r.entity_type)


def write_report(path, rows: list[dict], columns: list[str]) -> None:
    df = pd.DataFrame(rows, columns=columns)
    for col in ("season", "round"):
        if col in df:
            df[col] = df[col].astype("Int64")
    df.drop_duplicates().sort_values(columns[:2]).to_csv(path, index=False)


if __name__ == "__main__":
    main()
