"""Stream the daily Wikimedia files, keep F1 and control rows, record totals (SPEC.md §6).

Progress is committed one month at a time: the month's parquet and the country totals
are written first, then the manifest. An interrupted run redoes at most one month.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from itertools import groupby

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
from tqdm import tqdm

from common import (PROCESSED, RAW, REFERENCE, get_logger, is_low_coverage, load_config,
                    make_session)

log = get_logger("pull_pageviews")

PAGEVIEWS_DIR = PROCESSED / "pageviews"
TOTALS_PATH = PROCESSED / "country_totals_daily.parquet"
MANIFEST_PATH = PROCESSED / "pull_manifest.csv"
N_FIELDS = 7  # country, country_code, project, page_id, page_title, item_id, views
MANIFEST_COLUMNS = ["date", "status", "http_status", "bytes", "rows_total", "rows_en",
                    "rows_kept", "fetched_at_utc"]

PAGE_SCHEMA = pa.schema([
    ("date", pa.date32()), ("country_code", pa.string()), ("country", pa.string()),
    ("page_id", pa.int64()), ("page_title", pa.string()), ("item_id", pa.string()),
    ("views", pa.int64()), ("in_article_set", pa.bool_()), ("low_coverage", pa.bool_()),
])
TOTALS_SCHEMA = pa.schema([
    ("date", pa.date32()), ("country_code", pa.string()), ("country", pa.string()),
    ("views_all_projects", pa.int64()), ("views_en", pa.int64()), ("rows_all", pa.int64()),
    ("rows_en", pa.int64()), ("min_views", pa.int64()), ("low_coverage", pa.bool_()),
])


class FormatError(Exception):
    """The file does not look like SPEC §6.1 says. Never retried or silently skipped."""


class TruncatedError(Exception):
    pass


_ESCAPE = re.compile(r"\\(.)")


def unquote_field(value: str) -> str:
    """The files quote some fields: empty is written as two quote characters, and a title
    containing a quote is wrapped in quotes with backslash escapes."""
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return _ESCAPE.sub(r"\1", value[1:-1])
    return value


# ------------------------------------------------------------------ one day (worker)
def iter_lines(response, counter: dict, raw_file=None):
    """Decoded lines from a streaming response; counts bytes and rejects a cut-off file."""
    tail = b""
    for chunk in response.iter_content(chunk_size=1 << 18):
        counter["bytes"] += len(chunk)
        if raw_file:
            raw_file.write(chunk)
        parts = (tail + chunk).split(b"\n")
        tail = parts.pop()
        yield from (p.decode("utf-8") for p in parts)
    if tail:
        raise TruncatedError(f"file does not end with a newline after {counter['bytes']} bytes")


def filter_day(lines, day: date, cfg: dict, qids: set, page_ids: set) -> tuple[list, list, int, int]:
    project = cfg["pageviews"]["project"]
    title_matches = re.compile(cfg["pageviews"]["title_regex"]).search
    totals: dict[str, list] = {}  # code -> [name, views_all, views_en, rows_all, rows_en, min_views]
    kept: list[tuple] = []
    flags: dict[str, bool] = {}
    rows_total = rows_en = 0

    for line in lines:
        fields = line.rstrip("\r").split("\t")
        try:
            if len(fields) != N_FIELDS:
                raise ValueError(f"{len(fields)} fields")
            country, code, row_project, page_id, title, item_id, views = fields
            views = int(views)
            total = totals.get(code)
            if total is None:
                total = totals[code] = [country, 0, 0, 0, 0, views]
                flags[code] = is_low_coverage(cfg, day, code)
            rows_total += 1
            total[1] += views
            total[3] += 1
            if views < total[5]:
                total[5] = views
            if row_project != project:
                continue
            rows_en += 1
            total[2] += views
            total[4] += 1
            page_id = int(page_id)
        except ValueError as exc:
            raise FormatError(f"{day}: unexpected row ({exc}): {line[:200]!r}") from exc
        title, item_id = unquote_field(title), unquote_field(item_id)
        in_set = page_id in page_ids  # the panel's join rule (common.match_articles)
        # item_id only widens what is kept, so the join rule can change without re-downloading.
        if in_set or item_id in qids or title_matches(title):
            kept.append((day, code, country, page_id, title, item_id, views, in_set, flags[code]))

    total_rows = [(day, code, t[0], t[1], t[2], t[3], t[4], t[5], flags[code])
                  for code, t in totals.items()]
    return kept, total_rows, rows_total, rows_en


def to_table(rows: list[tuple], schema: pa.Schema) -> pa.Table:
    columns = list(zip(*rows)) if rows else [[] for _ in schema]
    return pa.table([pa.array(c, type=f.type) for c, f in zip(columns, schema)], schema=schema)


def pull_day(day: date, cfg: dict, qids: set, page_ids: set, keep_raw: bool) -> dict:
    url = f"{cfg['pageviews']['base_url']}{day.isoformat()}.tsv"
    max_retries = cfg["pageviews"]["max_retries"]
    session = make_session(cfg, max_retries=0)  # retries are handled here, incl. mid-stream
    result = {"date": day, "status": "error", "http_status": None, "bytes": 0, "rows_total": 0,
              "rows_en": 0, "rows_kept": 0, "pages": None, "totals": None, "message": ""}

    for attempt in range(max_retries + 1):
        counter = {"bytes": 0}
        raw_path = RAW / f"{day.isoformat()}.tsv"
        part_path = raw_path.with_suffix(".part.tsv")
        retry_after = None
        try:
            with session.get(url, stream=True, timeout=(15, 120)) as response:
                result["http_status"] = response.status_code
                if response.status_code == 404:
                    result["status"] = "missing"
                    break
                if response.status_code == 429 or response.status_code >= 500:
                    retry_after = response.headers.get("Retry-After")
                    raise requests.HTTPError(f"HTTP {response.status_code}")
                if response.status_code != 200:
                    result["message"] = f"HTTP {response.status_code}"
                    break
                raw_file = open(part_path, "wb") if keep_raw else None
                try:
                    kept, totals, rows_total, rows_en = filter_day(
                        iter_lines(response, counter, raw_file), day, cfg, qids, page_ids)
                finally:
                    if raw_file:
                        raw_file.close()
            if keep_raw:
                os.replace(part_path, raw_path)
            result.update(
                status="ok" if rows_total else "empty", bytes=counter["bytes"],
                rows_total=rows_total, rows_en=rows_en, rows_kept=len(kept),
                pages=to_table(kept, PAGE_SCHEMA), totals=to_table(totals, TOTALS_SCHEMA),
                message="",
            )
            break
        except FormatError as exc:
            result.update(bytes=counter["bytes"], message=str(exc), format_error=True)
            break
        except (requests.RequestException, TruncatedError, UnicodeDecodeError, OSError) as exc:
            result.update(bytes=counter["bytes"], message=f"{type(exc).__name__}: {exc}")
            if attempt < max_retries:
                delay = int(retry_after) if (retry_after or "").isdigit() else 2 ** (attempt + 1)
                time.sleep(delay)
    result["fetched_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return result


# ------------------------------------------------------------------ storage (parent)
def read_manifest() -> pd.DataFrame:
    if MANIFEST_PATH.exists():
        return pd.read_csv(MANIFEST_PATH, dtype={"date": str, "status": str})
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def write_atomic(table: pa.Table, path) -> None:
    tmp = path.with_suffix(".tmp")
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, path)


def upsert(path, new_tables: list[pa.Table], days: list[date], schema: pa.Schema, sort_by: list) -> None:
    """Replace the rows of `days` in `path` with `new_tables`."""
    tables = list(new_tables)
    if path.exists():
        old = pq.read_table(path, schema=schema)
        replaced = pc.is_in(old["date"], value_set=pa.array(days, type=pa.date32()))
        tables.insert(0, old.filter(pc.invert(replaced)))
    table = pa.concat_tables(tables).sort_by([(c, "ascending") for c in sort_by])
    write_atomic(table, path)


def commit_month(month: str, results: list[dict]) -> None:
    manifest = read_manifest()
    already_ok = set(manifest.loc[manifest["status"] == "ok", "date"])
    # A failed re-pull (--force) must not replace a good day.
    keep = []
    for r in results:
        if r["status"] != "ok" and r["date"].isoformat() in already_ok:
            log.warning("%s: re-pull returned %s; keeping the earlier ok data", r["date"], r["status"])
        else:
            keep.append(r)
    if not keep:
        return
    stored = [r for r in keep if r["status"] in ("ok", "empty")]
    if stored:
        days = [r["date"] for r in stored]
        upsert(PAGEVIEWS_DIR / f"{month}.parquet", [r["pages"] for r in stored], days, PAGE_SCHEMA,
               ["date", "country_code", "page_id"])
        upsert(TOTALS_PATH, [r["totals"] for r in stored], days, TOTALS_SCHEMA,
               ["date", "country_code"])

    new = pd.DataFrame([{**r, "date": r["date"].isoformat()} for r in keep])[MANIFEST_COLUMNS]
    frames = [manifest[~manifest["date"].isin(new["date"])], new]
    manifest = pd.concat([f for f in frames if len(f)], ignore_index=True).sort_values("date")
    manifest = manifest.astype({c: "Int64" for c in ("http_status", "bytes", "rows_total",
                                                      "rows_en", "rows_kept")})
    tmp = MANIFEST_PATH.with_suffix(".tmp")
    manifest.to_csv(tmp, index=False)
    os.replace(tmp, MANIFEST_PATH)


# ------------------------------------------------------------------ main
def article_ids() -> tuple[set, set]:
    path = REFERENCE / "articles.csv"
    if not path.exists():
        sys.exit("articles.csv not found: run `make articles` first")
    df = pd.read_csv(path, usecols=["item_id", "page_id"], dtype={"item_id": str},
                     keep_default_na=False)
    return set(df["item_id"]) - {""}, set(df["page_id"].astype(int))


def requested_dates(args, cfg: dict) -> list[date]:
    if args.dates:
        if args.start or args.end:
            sys.exit("use either --dates or --start/--end")
        return sorted({date.fromisoformat(d.strip()) for d in args.dates.split(",") if d.strip()})
    start = date.fromisoformat(args.start or cfg["pageviews"]["start_date"])
    end = date.fromisoformat(args.end or cfg["pageviews"]["end_date"])
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dates", help="comma-separated YYYY-MM-DD")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--force", action="store_true", help="re-pull days already marked ok")
    parser.add_argument("--keep-raw", action="store_true", help="also save raw files to data/raw/")
    args = parser.parse_args()
    cfg = load_config()
    keep_raw = args.keep_raw or cfg["pageviews"]["keep_raw"]
    qids, page_ids = article_ids()
    PAGEVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    if keep_raw:
        RAW.mkdir(parents=True, exist_ok=True)

    days = requested_dates(args, cfg)
    manifest = read_manifest()
    done = set() if args.force else set(manifest.loc[manifest["status"] == "ok", "date"])
    todo = [d for d in days if d.isoformat() not in done]
    log.info("%d day(s) requested, %d already ok, %d to pull", len(days), len(days) - len(todo), len(todo))

    summary: dict[str, list] = {}
    format_errors = []
    with ProcessPoolExecutor(max_workers=cfg["pageviews"]["workers"]) as pool, \
            tqdm(total=len(todo), unit="day", disable=not todo) as bar:
        for month, group in groupby(todo, key=lambda d: d.strftime("%Y-%m")):
            futures = [pool.submit(pull_day, d, cfg, qids, page_ids, keep_raw) for d in group]
            results = []
            for future in as_completed(futures):
                r = future.result()
                results.append(r)
                bar.update()
                summary.setdefault(r["status"], []).append(r["date"].isoformat())
                if r["status"] != "ok":
                    tqdm.write(f"{r['date']}: {r['status']} (HTTP {r['http_status']}) {r['message']}")
                if r.get("format_error"):
                    format_errors.append(r["message"])
            commit_month(month, results)
            if format_errors:
                sys.exit("STOPPING: file format differs from SPEC §6.1:\n" + "\n".join(format_errors))

    for status, found in sorted(summary.items()):
        listed = "" if status == "ok" else ": " + ", ".join(sorted(found))
        log.info("%s: %d day(s)%s", status, len(found), listed)
    if "error" in summary:
        sys.exit("some days failed; run the same command again to retry them")


if __name__ == "__main__":
    main()
