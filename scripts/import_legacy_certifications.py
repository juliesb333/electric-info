#!/usr/bin/env python3
"""Import the repository's legacy certification CSV into CertPath JSON.

This importer preserves source values but does not promote them to verified
official data. Future official-source importers should update individual fields
and their verification metadata instead of changing legacy provenance.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "electric_certificates.csv"
DEFAULT_OUTPUT = ROOT / "docs/certpath/data/certifications.json"

FEATURED_IDS = {
    "jeongi-gisa",
    "jeongi-sanup-gisa",
    "jeongi-gongsa-gisa",
    "jeongiseolbi-elevator-gisa",
}

CATEGORIES = [
    {"id": "electric", "name": "전기·전자", "icon": "bolt", "available": True},
    {"id": "it", "name": "IT·정보통신", "icon": "code", "available": False},
    {"id": "business", "name": "경영·회계", "icon": "chart", "available": False},
    {"id": "construction", "name": "건축·토목", "icon": "building", "available": False},
    {"id": "safety", "name": "안전·환경", "icon": "shield", "available": False},
    {"id": "mechanical", "name": "기계·자동차", "icon": "settings", "available": False},
    {"id": "data", "name": "데이터·분석", "icon": "database", "available": False},
    {"id": "trade", "name": "무역·물류", "icon": "truck", "available": False},
    {"id": "other", "name": "기타", "icon": "grid", "available": False},
]


def qualification_type(name: str) -> str | None:
    base_name = name.replace("(폐지)", "")
    for value in ("산업기사", "기능장", "기술사", "기사"):
        if base_name.endswith(value):
            return value
    return None


def legacy_credit(value: str) -> int | None:
    value = value.strip()
    return int(value) if value else None


def convert_row(row: dict[str, str], row_number: int) -> dict:
    name = row["종목"].strip()
    cert_id = row["slug"].strip()
    discontinued = "(폐지)" in name
    grade = qualification_type(name)

    return {
        "id": cert_id,
        "names": {"ko": name, "en": None},
        "officialQualificationCode": None,
        "classification": {
            "category": "전기·전자",
            "subcategory": row["종분류"].strip(),
            "legacyJobClassificationNumber": row["직무번호"].strip(),
        },
        "qualification": {"type": grade, "grade": grade},
        "status": "discontinued" if discontinued else "active",
        "statusNotes": "원본 명칭에 폐지 표시" if discontinued else None,
        "administeringOrganization": None,
        "eligibilityRequirements": None,
        "examination": {
            "written": {"subjects": None, "method": None},
            "practical": {"subjects": None, "method": None},
        },
        "fees": {"currency": "KRW", "written": None, "practical": None},
        "examinationSchedules": None,
        "passRatesByYear": None,
        "academicCreditRecognition": {
            "legacyValues": {
                "associateDegree": legacy_credit(row["인정학점_전문"]),
                "bachelorDegree": legacy_credit(row["인정학점_학사"]),
                "unit": "학점",
                "sourceId": "legacy_electric_certificates_csv",
                "verificationStatus": "legacy_unverified",
            },
            "currentOfficial": None,
        },
        "relatedAcademicMajors": None,
        "officialSourceUrls": None,
        "sourcePublicationDates": None,
        "lastVerifiedDate": None,
        "legacy": {
            "sourceRow": row_number,
            "url": f"../{cert_id}.html",
            "jobClassificationNumber": row["직무번호"].strip(),
        },
        "featured": cert_id in FEATURED_IDS,
        "verification": {
            "overall": "legacy_unverified",
            "fields": {
                "names.ko": "legacy_source",
                "names.en": "not_available",
                "officialQualificationCode": "not_verified",
                "classification.category": "legacy_source",
                "classification.subcategory": "legacy_source",
                "classification.legacyJobClassificationNumber": "legacy_source",
                "qualification.type": "derived_from_legacy_name",
                "qualification.grade": "derived_from_legacy_name",
                "status": "derived_from_legacy_name",
                "administeringOrganization": "not_verified",
                "eligibilityRequirements": "not_verified",
                "examination": "not_verified",
                "fees": "not_verified",
                "examinationSchedules": "not_verified",
                "passRatesByYear": "not_verified",
                "academicCreditRecognition.legacyValues": "legacy_unverified",
                "academicCreditRecognition.currentOfficial": "not_verified",
                "relatedAcademicMajors": "not_verified",
                "officialSourceUrls": "not_verified",
                "sourcePublicationDates": "not_verified",
                "lastVerifiedDate": "not_verified",
                "legacy.url": "legacy_source",
                "legacy.jobClassificationNumber": "legacy_source",
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    with args.source.open(encoding="utf-8-sig", newline="") as source_file:
        rows = list(csv.DictReader(source_file))

    ids = [row["slug"].strip() for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate certification IDs found in legacy CSV")

    dataset = {
        "schemaVersion": "1.0.0",
        "dataset": {
            "name": "CertPath certification catalog",
            "language": "ko-KR",
            "recordCount": len(rows),
            "legacySource": {
                "id": "legacy_electric_certificates_csv",
                "path": "electric_certificates.csv",
                "publicationDate": None,
                "verificationStatus": "legacy_unverified",
            },
        },
        "verificationStatuses": {
            "verified_official": "공식 출처로 검증됨",
            "legacy_source": "기존 저장소 자료에서 이관됨",
            "legacy_unverified": "기존 값이며 최신 공식 검증 전",
            "derived_from_legacy_name": "기존 명칭에서 파생됨",
            "not_verified": "공식 정보 확인 필요",
            "not_available": "제공된 정보 없음",
        },
        "categories": CATEGORIES,
        "certifications": [
            convert_row(row, index)
            for index, row in enumerate(rows, start=2)
        ],
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Imported {len(rows)} legacy certifications to {args.output}")


if __name__ == "__main__":
    main()
