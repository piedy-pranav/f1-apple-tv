"""Import the manual workbook into the three manual CSVs (docs/DECISIONS.md D8, D9).

data/reference/f1_manual_files.xlsx is the source of truth. This script writes
viewership_us_manual.csv, treatment_manual.csv and race_exceptions_manual.csv, keeping only the
SPEC §8 columns, dropping WEAK_SOURCE and EXCLUDED viewership rows and normalising types. Never edit the CSVs by hand.
"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

from common import MANUAL_SCHEMAS, REFERENCE, ManualFileError, get_logger, load_manual

log = get_logger("import_manual")

WORKBOOK = REFERENCE / "f1_manual_files.xlsx"
SHEETS = {"viewership_us_manual": "viewership_us_manual.csv",
          "treatment_manual": "treatment_manual.csv",
          "race_exceptions_manual": "race_exceptions_manual.csv"}
EXPECTED_ROWS = {"viewership_us_manual.csv": 52, "treatment_manual.csv": 28,
                 "race_exceptions_manual.csv": 20}
DROP_STATUS = ("WEAK_SOURCE", "EXCLUDED")  # D8


def clean_cell(value, kind: str, where: str) -> str:
    """Excel cell -> CSV text. Ints never get '.0'; booleans become true/false."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if kind == "bool":
        text = str(value).strip().lower()
        mapped = {"true": "true", "1": "true", "yes": "true", "false": "false", "0": "false", "no": "false",
                  "": ""}
        if text not in mapped:
            sys.exit(f"{where}: cannot read {value!r} as a boolean")
        return mapped[text]
    text = str(value).strip()
    if kind == "int" and text:
        text = text.replace(",", "")
        if re.fullmatch(r"\d+\.0+", text):
            text = text.split(".")[0]
        if not re.fullmatch(r"\d+", text):
            sys.exit(f"{where}: {value!r} is not a whole number")
    return text


def convert(sheet: str, raw: pd.DataFrame, name: str) -> pd.DataFrame:
    schema = MANUAL_SCHEMAS[name]
    missing = [c for c in schema["columns"] if c not in raw.columns]
    if missing:
        sys.exit(f"sheet {sheet}: missing column(s) {missing}")
    if sheet == "viewership_us_manual":
        weak = raw["review_status"].astype(str).str.strip().isin(DROP_STATUS)
        for r in raw[weak].itertuples():
            log.info("dropped %s row: %s round %s %s", r.review_status, r.season, r.round, r.race_name)
        raw = raw[~weak]
    out = pd.DataFrame(index=raw.index)
    for column in schema["columns"]:
        kind = "int" if column in schema["int"] else "bool" if column in schema["bool"] else "text"
        out[column] = [clean_cell(v, kind, f"sheet {sheet}, row {i + 2}, column {column}")
                       for i, v in raw[column].items()]
    return out.reset_index(drop=True)


def main() -> None:
    if not WORKBOOK.exists():
        sys.exit(f"{WORKBOOK} not found")
    book = pd.read_excel(WORKBOOK, sheet_name=list(SHEETS), dtype=object)
    races = pd.read_csv(REFERENCE / "races.csv", dtype={"race_id": str})
    known = set(zip(races["season"], races["round"].astype("Int64")))
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp)
        for sheet, name in SHEETS.items():
            df = convert(sheet, book[sheet], name)
            df.to_csv(staged / name, index=False)
            try:
                checked = load_manual(name, staged)  # keys, source_url, access_type, types
            except ManualFileError as exc:
                sys.exit(f"{sheet}: {exc}")
            if "round" in checked:
                bad = [k for k in zip(checked["season"], checked["round"]) if k not in known]
                if bad:
                    sys.exit(f"{sheet}: (season, round) not in races.csv: {bad}")
            n = len(checked)
            log.info("%s: %d rows (expected %d)", name, n, EXPECTED_ROWS[name])
            if n != EXPECTED_ROWS[name]:
                sys.exit(f"{name}: {n} rows, expected {EXPECTED_ROWS[name]}; nothing written")
        for name in SHEETS.values():
            shutil.copyfile(staged / name, REFERENCE / name)
    log.info("wrote %s", ", ".join(SHEETS.values()))


if __name__ == "__main__":
    main()
