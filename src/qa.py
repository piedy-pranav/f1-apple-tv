"""QA checks and reports (SPEC.md §7.5)."""
from __future__ import annotations

import argparse
import sys
from datetime import date

import pandas as pd
import pyarrow.parquet as pq

from common import PROCESSED, get_logger, load_articles, match_articles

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
        observed, titles, matched_on = None, "", ""
        if article is not None and path.exists():
            rows = pq.read_table(path, filters=[
                ("date", "=", date.fromisoformat(day)), ("country_code", "=", country)]).to_pandas()
            rows = rows[(match_articles(rows, articles) == article).fillna(False)]
            if len(rows):
                observed = int(rows["views"].sum())
                titles = ";".join(sorted(rows["page_title"]))
                matched_on = ";".join(sorted({"item_id" if q else "page_id" for q in rows["item_id"]}))
        results.append({
            "date": day, "country": country, "item": item, "page_title_in_file": titles,
            "matched_on": matched_on, "expected": expected, "observed": observed,
            "pass": observed == expected,
        })
    return pd.DataFrame(results).astype({"observed": "Int64"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regression", action="store_true", help="run only the regression values")
    args = parser.parse_args()
    if not args.regression:
        sys.exit("only --regression is implemented so far")
    results = regression_checks()
    print(results.to_string(index=False))
    if not results["pass"].all():
        sys.exit(f"REGRESSION FAILED: {int((~results['pass']).sum())} of {len(results)} values differ")
    log.info("All %d regression values match", len(results))


if __name__ == "__main__":
    main()
