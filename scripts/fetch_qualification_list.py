#!/usr/bin/env python3
"""Fetch and normalize the official national qualification catalog."""

from __future__ import annotations

import argparse
from pathlib import Path

from qnet_api import (
    QUALIFICATION_LIST_BASE,
    QNetClient,
    QNetError,
    api_key_from_environment,
    atomic_write_batch,
    json_bytes,
    sanitize_xml,
    utc_now,
)


FIELDS = (
    "jmcd",
    "jmfldnm",
    "qualgbcd",
    "qualgbnm",
    "seriescd",
    "seriesnm",
    "obligfldcd",
    "obligfldnm",
    "mdobligfldcd",
    "mdobligfldnm",
)


def normalize_record(item: dict[str, str | None]) -> dict:
    return {
        "officialQualificationCode": item.get("jmcd"),
        "nameKo": item.get("jmfldnm"),
        "qualificationTypeCode": item.get("qualgbcd"),
        "qualificationTypeName": item.get("qualgbnm"),
        "qualificationGradeCode": item.get("seriescd"),
        "qualificationGradeName": item.get("seriesnm"),
        "majorCategoryCode": item.get("obligfldcd"),
        "majorCategoryName": item.get("obligfldnm"),
        "subcategoryCode": item.get("mdobligfldcd"),
        "subcategoryName": item.get("mdobligfldnm"),
        "raw": {field: item.get(field) for field in FIELDS},
    }


def build_payload(response, retrieved_at: str) -> dict:
    records = [normalize_record(item) for item in response.items]
    for record in records:
        if not record["officialQualificationCode"] or not record["nameKo"]:
            raise QNetError(
                "Qualification response contains an item without jmcd or jmfldnm."
            )
    return {
        "schemaVersion": "1.0.0",
        "status": "retrieved",
        "source": {
            "provider": "한국산업인력공단",
            "service": "InquiryListNationalQualifcationSVC",
            "operation": "getList",
            "endpoint": f"{QUALIFICATION_LIST_BASE}/getList",
            "transport": "https",
            "serviceKeyParameter": response.service_key_parameter,
            "serviceKeyParameterStatus": (
                "request_succeeded; authenticated enforcement requires "
                "manual workflow confirmation"
            ),
            "retrievedAt": retrieved_at,
            "resultCode": response.result_code,
            "resultMessage": response.result_message,
        },
        "recordCount": len(records),
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/qnet/qualification-catalog.json"),
    )
    parser.add_argument("--sample-xml", type=Path)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--minimum-interval", type=float, default=0.35)
    args = parser.parse_args()

    api_key = api_key_from_environment()
    client = QNetClient(
        api_key,
        timeout=args.timeout,
        retries=args.retries,
        minimum_interval=args.minimum_interval,
    )
    response = client.request(
        QUALIFICATION_LIST_BASE,
        "getList",
        service_key_parameters=("ServiceKey", "serviceKey"),
    )
    retrieved_at = utc_now()
    payload = build_payload(response, retrieved_at)

    outputs = {args.output: json_bytes(payload)}
    if args.sample_xml:
        outputs[args.sample_xml] = sanitize_xml(
            response.raw_xml, [api_key]
        )
    atomic_write_batch(outputs)

    print(
        f"Fetched {payload['recordCount']} qualification records over HTTPS; "
        f"service-key parameter={response.service_key_parameter}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except QNetError as exc:
        print(f"Q-Net qualification fetch failed: {exc}")
        raise SystemExit(1)
