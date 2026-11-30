#!/usr/bin/env python3
"""Build CertPath's browser data bundle and static certification pages."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "docs/certpath/data/certifications.json"
SCHEMA_PATH = ROOT / "docs/certpath/data/certifications.schema.json"
CLIENT_DATA_PATH = ROOT / "docs/certpath/assets/data.js"
TEMPLATE_PATH = ROOT / "docs/certpath/templates/certification-detail.html"
DETAIL_DIR = ROOT / "docs/certpath/certifications"


def validate_dataset(data: dict) -> None:
    required_top_level = {
        "schemaVersion",
        "dataset",
        "verificationStatuses",
        "categories",
        "certifications",
    }
    missing = required_top_level - data.keys()
    if missing:
        raise ValueError(f"Dataset is missing keys: {sorted(missing)}")

    certifications = data["certifications"]
    if data["dataset"]["recordCount"] != len(certifications):
        raise ValueError("dataset.recordCount does not match certifications")

    ids = [cert["id"] for cert in certifications]
    if len(ids) != len(set(ids)):
        raise ValueError("Certification IDs must be unique")

    required_cert_keys = {
        "id",
        "names",
        "officialQualificationCode",
        "classification",
        "qualification",
        "status",
        "administeringOrganization",
        "eligibilityRequirements",
        "examination",
        "fees",
        "examinationSchedules",
        "passRatesByYear",
        "academicCreditRecognition",
        "relatedAcademicMajors",
        "officialSourceUrls",
        "sourcePublicationDates",
        "lastVerifiedDate",
        "legacy",
        "verification",
    }
    for cert in certifications:
        cert_missing = required_cert_keys - cert.keys()
        if cert_missing:
            raise ValueError(f"{cert.get('id')}: missing {sorted(cert_missing)}")
        if not re.fullmatch(r"[a-z0-9-]+", cert["id"]):
            raise ValueError(f"{cert['id']}: ID must be URL-safe")
        legacy_credit = cert["academicCreditRecognition"]["legacyValues"]
        if legacy_credit and legacy_credit["verificationStatus"] != "legacy_unverified":
            raise ValueError(f"{cert['id']}: legacy credit must remain unverified")

    if not SCHEMA_PATH.exists():
        raise ValueError(f"Schema file is missing: {SCHEMA_PATH}")


def text_or_pending(value) -> str:
    if value is None or value == []:
        return '<span class="unverified">공식 정보 확인 필요</span>'
    if isinstance(value, list):
        return ", ".join(html.escape(str(item)) for item in value)
    return html.escape(str(value))


def related_cards(cert: dict, certifications: list[dict]) -> str:
    related = [
        item
        for item in certifications
        if item["id"] != cert["id"]
        and item["classification"]["subcategory"]
        == cert["classification"]["subcategory"]
    ][:3]
    if not related:
        return "<p>등록된 관련 자격증이 없습니다.</p>"
    return "".join(
        (
            f'<a class="related-item" href="{html.escape(item["id"])}.html">'
            f'<strong>{html.escape(item["names"]["ko"])}</strong>'
            f'<span>{html.escape(item["qualification"]["grade"] or "등급 확인 필요")}'
            f' · {html.escape(item["classification"]["subcategory"])}</span></a>'
        )
        for item in related
    )


def official_sources(cert: dict) -> str:
    sources = cert["officialSourceUrls"]
    if not sources:
        return (
            '<div class="info-alert"><span><strong>등록된 공식 출처 없음</strong><br>'
            "공식 URL과 발행일은 향후 검증 작업 후 추가됩니다.</span></div>"
        )
    return "".join(
        (
            f'<a class="source-link" href="{html.escape(source["url"])}" '
            f'target="_blank" rel="noopener">{html.escape(source["label"])}'
            '<span aria-hidden="true">↗</span></a>'
        )
        for source in sources
    )


def legacy_credits(cert: dict) -> tuple[str, str]:
    values = cert["academicCreditRecognition"]["legacyValues"]
    if not values:
        pending = '<span class="unverified">공식 정보 확인 필요</span>'
        return pending, pending
    associate = values["associateDegree"]
    bachelor = values["bachelorDegree"]
    return (
        f"{associate}학점*" if associate is not None else "공식 정보 확인 필요",
        f"{bachelor}학점*" if bachelor is not None else "공식 정보 확인 필요",
    )


def render_page(template: str, cert: dict, certifications: list[dict]) -> str:
    safe = lambda value: html.escape(str(value))
    associate_credit, bachelor_credit = legacy_credits(cert)
    status_label = "폐지" if cert["status"] == "discontinued" else "시행 중"
    status_class = " muted" if cert["status"] == "discontinued" else ""
    legacy_page = f"../../{cert['id']}.html"

    replacements = {
        "PAGE_TITLE": safe(f"{cert['names']['ko']} 자격증 정보 | CertPath"),
        "META_DESCRIPTION": safe(
            f"{cert['names']['ko']}의 기존 분류·학점 자료와 공식 검증 상태를 확인하세요."
        ),
        "CERT_ID": safe(cert["id"]),
        "NAME_KO": safe(cert["names"]["ko"]),
        "NAME_EN": text_or_pending(cert["names"]["en"]),
        "CATEGORY": safe(cert["classification"]["category"]),
        "SUBCATEGORY": safe(cert["classification"]["subcategory"]),
        "JOB_NUMBER": safe(cert["classification"]["legacyJobClassificationNumber"]),
        "GRADE": safe(cert["qualification"]["grade"] or "등급 확인 필요"),
        "STATUS_LABEL": safe(status_label),
        "STATUS_CLASS": status_class,
        "ASSOCIATE_CREDIT": associate_credit,
        "BACHELOR_CREDIT": bachelor_credit,
        "OFFICIAL_CODE": text_or_pending(cert["officialQualificationCode"]),
        "ADMIN_ORG": text_or_pending(cert["administeringOrganization"]),
        "ELIGIBILITY": text_or_pending(cert["eligibilityRequirements"]),
        "WRITTEN_SUBJECTS": text_or_pending(
            cert["examination"]["written"]["subjects"]
        ),
        "WRITTEN_METHOD": text_or_pending(cert["examination"]["written"]["method"]),
        "PRACTICAL_SUBJECTS": text_or_pending(
            cert["examination"]["practical"]["subjects"]
        ),
        "PRACTICAL_METHOD": text_or_pending(
            cert["examination"]["practical"]["method"]
        ),
        "WRITTEN_FEE": text_or_pending(cert["fees"]["written"]),
        "PRACTICAL_FEE": text_or_pending(cert["fees"]["practical"]),
        "SCHEDULES": text_or_pending(cert["examinationSchedules"]),
        "PASS_RATES": text_or_pending(cert["passRatesByYear"]),
        "RELATED_MAJORS": text_or_pending(cert["relatedAcademicMajors"]),
        "RELATED_CARDS": related_cards(cert, certifications),
        "OFFICIAL_SOURCES": official_sources(cert),
        "LEGACY_PAGE_URL": safe(legacy_page),
        "LAST_VERIFIED": safe(cert["lastVerifiedDate"] or "공식 검증 대기"),
        "SOURCE_DATES": text_or_pending(cert["sourcePublicationDates"]),
    }
    page = template
    for key, value in replacements.items():
        page = page.replace("{{" + key + "}}", str(value))
    return page


def main() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_dataset(data)

    CLIENT_DATA_PATH.write_text(
        "// Generated by scripts/build_certpath.py. Do not edit directly.\n"
        "window.CERTPATH_DATASET = "
        + json.dumps(data, ensure_ascii=False, indent=2)
        + ";\n",
        encoding="utf-8",
    )

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    DETAIL_DIR.mkdir(parents=True, exist_ok=True)
    for cert in data["certifications"]:
        output = DETAIL_DIR / f"{cert['id']}.html"
        output.write_text(
            render_page(template, cert, data["certifications"]),
            encoding="utf-8",
        )

    print(
        f"Built client data and {len(data['certifications'])} certification pages"
    )


if __name__ == "__main__":
    main()
