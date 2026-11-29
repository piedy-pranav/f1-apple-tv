"""Shared helpers: config loading, paths, logging, HTTP session and JSON caching."""
from __future__ import annotations

import hashlib
import json
import logging
import time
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


def make_session(cfg: dict, max_retries: int = 5) -> requests.Session:
    """Session with the configured User-Agent and exponential backoff on 429/5xx."""
    retry = Retry(
        total=max_retries,
        backoff_factor=2.0,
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
        self.session = make_session(cfg, max_retries=6)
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
