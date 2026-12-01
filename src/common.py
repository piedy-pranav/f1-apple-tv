"""Shared helpers: config loading, paths, logging, HTTP session and JSON caching."""
from __future__ import annotations

import hashlib
import json
import logging
import time
import warnings
from pathlib import Path
from typing import Callable
from urllib.parse import urlencode

import requests
import yaml
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.yaml"
DATA = ROOT / "data"
RAW = DATA / "raw"
CACHE = DATA / "cache"
REFERENCE = DATA / "reference"
PROCESSED = DATA / "processed"
QA = ROOT / "reports" / "qa"


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def get_logger(name: str) -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    return logging.getLogger(name)


class _LoggedRetry(Retry):
    """Say why a request is stalling instead of sleeping silently on a rate limit."""

    def sleep(self, response=None):
        if response is not None and response.status == 429:
            wait = response.headers.get("Retry-After", "a backoff interval of")
            logging.getLogger("http").warning("rate limited (HTTP 429); waiting %s s before retrying", wait)
        super().sleep(response)


def make_session(cfg: dict, max_retries: int = 5) -> requests.Session:
    """Session with the configured User-Agent and exponential backoff on 429/5xx."""
    retry = _LoggedRetry(
        total=max_retries,
        backoff_factor=2.0,
        backoff_max=60,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.headers["User-Agent"] = cfg["user_agent"]
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class CachedClient:
    """GET JSON with an on-disk cache and a minimum delay between live calls."""

    def __init__(self, cfg: dict, namespace: str, min_interval: float, refresh: bool = False):
        # Generous: Jolpica's hourly limit can mean many short waits in a row.
        self.session = make_session(cfg, max_retries=40)
        self.cache_dir = CACHE / namespace
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = min_interval
        self.refresh = refresh
        self._last_call = 0.0

    def get_json(
        self,
        url: str,
        params: dict | None = None,
        cache_if: Callable[[object], bool] | None = None,
    ):
        """Return parsed JSON. `cache_if(payload)` can veto caching (e.g. results not yet published)."""
        full_url = f"{url}?{urlencode(params)}" if params else url
        path = self.cache_dir / f"{hashlib.sha1(full_url.encode()).hexdigest()}.json"
        if path.exists() and not self.refresh:
            return json.loads(path.read_text(encoding="utf-8"))["payload"]

        wait = self.min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        response = self.session.get(full_url, timeout=60)
        self._last_call = time.monotonic()
        response.raise_for_status()
        payload = response.json()

        if cache_if is None or cache_if(payload):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"url": full_url, "payload": payload}), encoding="utf-8")
            tmp.replace(path)
        return payload


JOLPICA_BASE = "https://api.jolpi.ca/ergast/f1"


def jolpica_pages(client: CachedClient, endpoint: str, cache_if=None) -> list[dict]:
    """All pages of a Jolpica endpoint, as a list of `MRData` objects."""
    pages, offset, limit = [], 0, 100
    while True:
        payload = client.get_json(
            f"{JOLPICA_BASE}/{endpoint}", {"limit": limit, "offset": offset}, cache_if=cache_if
        )
        data = payload["MRData"]
        pages.append(data)
        # The server may cap the page size below what we asked for, so step by its value.
        offset += int(data["limit"])
        if offset >= int(data["total"]):
            return pages


def is_low_coverage(cfg: dict, day, country_code: str) -> bool:
    """True for rows from partial or older-method files (config.data_quality)."""
    quality = cfg["data_quality"]
    iso = day.isoformat()
    if iso in quality["low_coverage_days"] or iso in quality["partial_days"]:
        return True
    start, end = quality["us_low_coverage_window"]
    return country_code == "US" and start <= iso <= end


def load_articles(directory: Path = REFERENCE):
    import pandas as pd

    path = directory / "articles.csv"
    if not path.exists():
        raise SystemExit("articles.csv not found: run `make articles` first")
    return pd.read_csv(path, dtype={"item_id": str}, keep_default_na=False)


def match_articles(rows, articles):
    """Index into `articles` for each pageview row (NA if none), matched on page_id only.

    This replaces SPEC's "item_id, else page_id" (team decision, data quality log item N):
    the source files tag some unrelated pages with F1 article QIDs, and leave others blank.
    """
    by_page = dict(zip(articles["page_id"].astype(int), articles.index))
    return rows["page_id"].map(by_page).astype("Int64")


# ---------------------------------------------------------------- manual files (SPEC §8)
ACCESS_TYPES = (
    "free_to_air", "pay_tv", "pay_tv_plus_some_fta", "subscription_streaming",
    "subscription_streaming_exclusive", "mixed",
)
# name -> columns by type; every column not listed stays a string
MANUAL_SCHEMAS = {
    "race_exceptions_manual.csv": {
        "keys": ["season", "round"],
        "columns": ["season", "round", "us_free_to_watch", "us_simulcast_partner",
                    "us_tubi_altcast", "source_url", "notes"],
        "int": ["season", "round"], "bool": ["us_free_to_watch", "us_tubi_altcast"],
    },
    "treatment_manual.csv": {
        "keys": ["country_code", "season"],
        "columns": ["country_code", "season", "broadcaster_primary", "access_type", "fta_races",
                    "f1tv_pro_available", "source_url", "notes"],
        "int": ["season", "fta_races"], "bool": ["f1tv_pro_available"],
    },
    "viewership_us_manual.csv": {
        "keys": ["season", "round"],
        "columns": ["season", "round", "race_name", "network", "avg_viewers", "peak_viewers",
                    "measurement", "source_url", "notes"],
        "int": ["season", "round", "avg_viewers", "peak_viewers"], "bool": [],
    },
}


class ManualFileError(SystemExit):
    pass


def load_manual(name: str, directory: Path = REFERENCE):
    """Read and validate a manual CSV. Header-only files give an empty, typed frame."""
    import pandas as pd

    schema = MANUAL_SCHEMAS[name]
    path = directory / name

    def fail(message: str):
        raise ManualFileError(f"{path.name}: {message}")

    if not path.exists():
        fail("file not found")
    try:
        with warnings.catch_warnings():
            # pandas only warns when it drops extra fields (e.g. an unquoted comma in notes).
            warnings.simplefilter("error", pd.errors.ParserWarning)
            df = pd.read_csv(path, dtype=str, keep_default_na=False, index_col=False)
    except (pd.errors.ParserError, pd.errors.ParserWarning) as exc:
        fail(f"cannot parse (quote any value that contains a comma): {exc}")
    missing = [c for c in schema["columns"] if c not in df.columns]
    if missing:
        fail(f"missing column(s) {missing}")
    df = df[schema["columns"]].apply(lambda s: s.str.strip())

    def lines(mask) -> list[int]:
        return [int(i) + 2 for i in df.index[mask]]  # 1-based, after the header

    for column in [*schema["keys"], "source_url"]:
        blank = df[column] == ""
        if blank.any():
            fail(f"missing {column} on line(s) {lines(blank)}")
    bad_url = ~df["source_url"].str.match(r"https?://\S+$")
    if bad_url.any():
        fail(f"source_url is not an http(s) URL on line(s) {lines(bad_url)}")
    if "access_type" in df:
        unknown = ~df["access_type"].isin(ACCESS_TYPES)
        if unknown.any():
            fail(f"unknown access_type {sorted(set(df.loc[unknown, 'access_type']))} on line(s) "
                 f"{lines(unknown)}; allowed: {list(ACCESS_TYPES)}")
    for column in schema["int"]:
        bad = (df[column] != "") & ~df[column].str.fullmatch(r"\d+")
        if bad.any():
            fail(f"{column} must be a whole number without separators, line(s) {lines(bad)}")
        df[column] = pd.to_numeric(df[column].replace("", None)).astype("Int64")
    for column in schema["bool"]:
        lowered = df[column].str.lower()
        bad = ~lowered.isin(["true", "false", ""])
        if bad.any():
            fail(f"{column} must be true, false or blank, line(s) {lines(bad)}")
        df[column] = lowered.map({"true": True, "false": False, "": None}).astype("boolean")
    dupes = df.duplicated(schema["keys"], keep=False)
    if dupes.any():
        fail(f"duplicate key {schema['keys']} on line(s) {lines(dupes)}")
    return df


US_ACCESS_TIERS = ("free_broadcast_abc", "cable_espn", "free_main_feed", "free_altcast_only",
                   "paid_simulcast", "paywalled")
LAS_VEGAS_2026_ROUND = 21  # fully free on Apple TV plus a Tubi altcast (docs/DECISIONS.md D4)


def us_access_tier(df):
    """US access tier per race (docs/NEXT_STEPS.md task 2). Needs season, round and the three
    us_* exception columns; a blank exception value counts as not free / no partner / no altcast."""
    import numpy as np
    import pandas as pd

    season = pd.to_numeric(df["season"])
    free = df["us_free_to_watch"].fillna(False).astype(bool)
    tubi = df["us_tubi_altcast"].fillna(False).astype(bool)
    netflix = df["us_simulcast_partner"].fillna("").astype(str).eq("Netflix")
    rnd = pd.to_numeric(df["round"])
    post = season == 2026
    conditions = [
        (season <= 2025) & free,
        season <= 2025,
        post & free & ~tubi,
        post & free & tubi & (rnd == LAS_VEGAS_2026_ROUND),
        post & tubi,
        post & netflix,
        post,
    ]
    values = ["free_broadcast_abc", "cable_espn", "free_main_feed", "free_main_feed",
              "free_altcast_only", "paid_simulcast", "paywalled"]
    tier = pd.Series(np.select(conditions, values, default=""), index=df.index)
    return tier.where(tier != "", None)


def load_viewership():
    """viewership_us_manual.csv plus is_big_data_panel (D2: `measurement` mentions Nielsen Big Data)."""
    df = load_manual("viewership_us_manual.csv")
    df["is_big_data_panel"] = df["measurement"].str.contains("big data", case=False, regex=False)
    return df
