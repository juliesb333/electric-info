#!/usr/bin/env python3
"""Validate Q-Net output and create exact-name legacy matching reports."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from qnet_api import atomic_write_batch, json_bytes


ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_name(value: str) -> str:
    return re.sub(r"\s+", "", value.replace("(폐지)", "")).strip()


def duplicate_values(records: list[dict], key: str) -> list[dict]:
    grouped = defaultdict(list)
    for record in records:
        value = record.get(key)
        if value:
            grouped[value].append(record)
    return [
        {"value": value, "count": len(items)}
        for value, items in sorted(grouped.items())
        if len(items) > 1
    ]


def validate_catalog(catalog: dict) -> list[str]:
    errors = []
    records = catalog.get("records")
    if catalog.get("status") != "retrieved" or not isinstance(records, list):
        return ["Catalog is not a retrieved record list."]
    if catalog.get("recordCount") != len(records):
        errors.append("Catalog recordCount does not match records.")
    for index, record in enumerate(records):
        code = record.get("officialQualificationCode")
        name = record.get("nameKo")
        if not isinstance(code, str) or not code:
            errors.append(f"Catalog record {index} has no string code.")
        if not isinstance(name, str) or not name:
            errors.append(f"Catalog record {index} has no name.")
    return errors


def build_match_report(catalog: dict, legacy_csv: Path) -> dict:
    records = catalog["records"]
    by_name = defaultdict(list)
    for record in records:
        if record.get("nameKo"):
            by_name[normalize_name(record["nameKo"])].append(record)

    with legacy_csv.open(encoding="utf-8-sig", newline="") as source:
        legacy_rows = list(csv.DictReader(source))

    matched = []
    unmatched = []
    ambiguous = []
    for row in legacy_rows:
        candidates = by_name.get(normalize_name(row["종목"]), [])
        legacy = {
            "legacyId": row["slug"],
            "legacyName": row["종목"],
            "legacySubcategory": row["종분류"],
            "legacyJobClassificationNumber": row["직무번호"],
        }
        if len(candidates) == 1:
            candidate = candidates[0]
            matched.append(
                {
                    **legacy,
                    "officialQualificationCode": candidate[
                        "officialQualificationCode"
                    ],
                    "officialName": candidate["nameKo"],
                    "matchMethod": "exact_normalized_name",
                }
            )
        elif not candidates:
            unmatched.append(legacy)
        else:
            ambiguous.append(
                {
                    **legacy,
                    "candidates": [
                        {
                            "officialQualificationCode": item[
                                "officialQualificationCode"
                            ],
                            "officialName": item["nameKo"],
                        }
                        for item in candidates
                    ],
                }
            )

    return {
        "schemaVersion": "1.0.0",
        "policy": {
            "automaticMatch": "exact_normalized_name_only",
            "fuzzyMatchingEnabled": False,
            "missingFromApiImpliesDiscontinued": False,
        },
        "summary": {
            "legacyCount": len(legacy_rows),
            "matchedCount": len(matched),
            "unmatchedCount": len(unmatched),
            "ambiguousCount": len(ambiguous),
        },
        "matched": matched,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
        "catalogConflicts": {
            "duplicateCodes": duplicate_values(
                records, "officialQualificationCode"
            ),
            "duplicateNames": duplicate_values(records, "nameKo"),
        },
    }


def validate_schedule(payload: dict) -> list[str]:
    errors = []
    records = payload.get("records")
    if payload.get("status") != "retrieved" or not isinstance(records, list):
        return ["Schedule data is not a retrieved record list."]
    if payload.get("recordCount") != len(records):
        errors.append("Schedule recordCount does not match records.")
    for index, record in enumerate(records):
        for section in record.get("dates", {}).values():
            values = section.values() if isinstance(section, dict) else [section]
            for value in values:
                if value is not None and not ISO_DATE.fullmatch(value):
                    errors.append(
                        f"Schedule record {index} has invalid normalized date {value}."
                    )
    return errors


def validate_fees(payload: dict) -> list[str]:
    errors = []
    records = payload.get("records")
    if payload.get("status") != "retrieved" or not isinstance(records, list):
        return ["Fee data is not a retrieved record list."]
    if payload.get("recordCount") != len(records):
        errors.append("Fee recordCount does not match records.")
    for index, record in enumerate(records):
        for amount in record.get("extractedAmounts", []):
            if not isinstance(amount.get("amount"), int):
                errors.append(f"Fee record {index} has a non-integer amount.")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--legacy-csv", type=Path)
    parser.add_argument("--match-report", type=Path)
    parser.add_argument("--schedules", type=Path)
    parser.add_argument("--fees", type=Path)
    args = parser.parse_args()

    catalog = load_json(args.catalog)
    errors = validate_catalog(catalog)
    report = None
    if args.legacy_csv:
        report = build_match_report(catalog, args.legacy_csv)
        conflicts = report["catalogConflicts"]
        if conflicts["duplicateCodes"]:
            errors.append("Catalog contains duplicate qualification codes.")
        if conflicts["duplicateNames"]:
            errors.append("Catalog contains duplicate qualification names.")
    if args.schedules:
        errors.extend(validate_schedule(load_json(args.schedules)))
    if args.fees:
        errors.extend(validate_fees(load_json(args.fees)))

    if report is not None and args.match_report:
        atomic_write_batch({args.match_report: json_bytes(report)})

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print(
        f"Validated {catalog['recordCount']} official qualification records."
    )
    if report:
        summary = report["summary"]
        print(
            "Legacy exact-name matching: "
            f"matched={summary['matchedCount']}, "
            f"unmatched={summary['unmatchedCount']}, "
            f"ambiguous={summary['ambiguousCount']}."
        )
    if args.schedules:
        print("Validated qualification-specific examination schedules.")
    if args.fees:
        print("Validated qualification-specific examination fees.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
