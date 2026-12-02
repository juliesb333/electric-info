#!/usr/bin/env python3
"""Fetch qualification-specific schedules and fee information."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from qnet_api import (
    EXAM_INFORMATION_BASE,
    JM_CODE_PARAMETERS,
    QNetClient,
    QNetError,
    api_key_from_environment,
    atomic_write_batch,
    json_bytes,
    normalize_yyyymmdd,
    sanitize_xml,
    utc_now,
)


SCHEDULE_FIELDS = (
    "jmfldnm",
    "implplannm",
    "docregstartdt",
    "docregenddt",
    "docexamstartdt",
    "docexamenddt",
    "docpassdt",
    "docsubmitstartdt",
    "docsubmitenddt",
    "pracregstartdt",
    "pracregenddt",
    "pracexamstartdt",
    "pracexamenddt",
    "pracpassstartdt",
    "pracpassenddt",
)

DATE_FIELDS = tuple(field for field in SCHEDULE_FIELDS if field.endswith("dt"))


def fetch_for_jmcd(client: QNetClient, operation: str, jmcd: str):
    first_empty = None
    for parameter_name in JM_CODE_PARAMETERS:
        response = client.request(
            EXAM_INFORMATION_BASE,
            operation,
            {parameter_name: jmcd},
        )
        if response.items:
            return response, parameter_name, "confirmed_with_records"
        if first_empty is None:
            first_empty = (response, parameter_name)
    response, parameter_name = first_empty
    return response, parameter_name, "no_records_casing_unconfirmed"


def normalize_schedule_items(
    items: list[dict[str, str | None]],
) -> tuple[list[dict], list[dict]]:
    records = []
    warnings = []
    for index, item in enumerate(items):
        normalized_dates = {}
        for field in DATE_FIELDS:
            normalized, warning = normalize_yyyymmdd(item.get(field))
            normalized_dates[field] = normalized
            if warning:
                warnings.append(
                    {
                        "recordIndex": index,
                        "field": field,
                        "rawValue": item.get(field),
                        "message": warning,
                    }
                )
        records.append(
            {
                "qualificationName": item.get("jmfldnm"),
                "implementationPlanName": item.get("implplannm"),
                "dates": {
                    "writtenRegistration": {
                        "start": normalized_dates["docregstartdt"],
                        "end": normalized_dates["docregenddt"],
                    },
                    "writtenExamination": {
                        "start": normalized_dates["docexamstartdt"],
                        "end": normalized_dates["docexamenddt"],
                    },
                    "writtenResult": normalized_dates["docpassdt"],
                    "documentSubmission": {
                        "start": normalized_dates["docsubmitstartdt"],
                        "end": normalized_dates["docsubmitenddt"],
                    },
                    "practicalRegistration": {
                        "start": normalized_dates["pracregstartdt"],
                        "end": normalized_dates["pracregenddt"],
                    },
                    "practicalExamination": {
                        "start": normalized_dates["pracexamstartdt"],
                        "end": normalized_dates["pracexamenddt"],
                    },
                    "practicalResult": {
                        "start": normalized_dates["pracpassstartdt"],
                        "end": normalized_dates["pracpassenddt"],
                    },
                },
                "raw": {field: item.get(field) for field in SCHEDULE_FIELDS},
            }
        )
    return records, warnings


def extract_unambiguous_amounts(contents: str | None) -> list[dict]:
    if not contents:
        return []
    amounts = []
    seen = set()
    label_pattern = re.compile(
        r"(필기|실기|응시료|수수료)[^0-9]{0,20}"
        r"([0-9]{1,3}(?:,[0-9]{3})*|[0-9]+)\s*원"
    )
    for label, amount_text in label_pattern.findall(contents):
        amount = int(amount_text.replace(",", ""))
        key = (label, amount)
        if key not in seen:
            amounts.append(
                {"context": label, "amount": amount, "currency": "KRW"}
            )
            seen.add(key)

    if not amounts:
        raw_amounts = re.findall(
            r"([0-9]{1,3}(?:,[0-9]{3})*|[0-9]+)\s*원", contents
        )
        if (
            len(raw_amounts) == 1
            and ("응시료" in contents or "수수료" in contents)
        ):
            amounts.append(
                {
                    "context": "general",
                    "amount": int(raw_amounts[0].replace(",", "")),
                    "currency": "KRW",
                }
            )
    return amounts


def normalize_fee_items(items: list[dict[str, str | None]]) -> list[dict]:
    return [
        {
            "qualificationName": item.get("jmfldnm"),
            "informationType": item.get("infogb"),
            "originalText": item.get("contents"),
            "extractedAmounts": extract_unambiguous_amounts(
                item.get("contents")
            ),
            "raw": {
                "jmfldnm": item.get("jmfldnm"),
                "infogb": item.get("infogb"),
                "contents": item.get("contents"),
            },
        }
        for item in items
    ]


def source_metadata(
    *,
    operation: str,
    response,
    jmcd: str,
    jm_parameter: str,
    casing_status: str,
    retrieved_at: str,
) -> dict:
    return {
        "provider": "한국산업인력공단",
        "service": "InquiryTestInformationNTQSVC",
        "operation": operation,
        "endpoint": f"{EXAM_INFORMATION_BASE}/{operation}",
        "transport": "https",
        "serviceKeyParameter": response.service_key_parameter,
        "serviceKeyParameterStatus": (
            "request_succeeded; authenticated enforcement requires "
            "manual workflow confirmation"
        ),
        "qualificationCodeParameter": jm_parameter,
        "parameterCasingStatus": casing_status,
        "officialQualificationCode": jmcd,
        "retrievedAt": retrieved_at,
        "resultCode": response.result_code,
        "resultMessage": response.result_message,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jmcd", required=True)
    parser.add_argument("--qualification-name")
    parser.add_argument(
        "--output-dir", type=Path, default=Path("artifacts/qnet")
    )
    parser.add_argument("--schedule-sample-xml", type=Path)
    parser.add_argument("--fee-sample-xml", type=Path)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("--minimum-interval", type=float, default=0.35)
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9A-Za-z-]+", args.jmcd):
        raise QNetError("jmcd contains unsupported characters.")

    api_key = api_key_from_environment()
    client = QNetClient(
        api_key,
        timeout=args.timeout,
        retries=args.retries,
        minimum_interval=args.minimum_interval,
    )

    schedule_response, schedule_parameter, schedule_casing = fetch_for_jmcd(
        client, "getJMList", args.jmcd
    )
    fee_response, fee_parameter, fee_casing = fetch_for_jmcd(
        client, "getFeeList", args.jmcd
    )

    retrieved_at = utc_now()
    schedule_records, schedule_warnings = normalize_schedule_items(
        schedule_response.items
    )
    fee_records = normalize_fee_items(fee_response.items)
    schedules_payload = {
        "schemaVersion": "1.0.0",
        "status": "retrieved",
        "source": source_metadata(
            operation="getJMList",
            response=schedule_response,
            jmcd=args.jmcd,
            jm_parameter=schedule_parameter,
            casing_status=schedule_casing,
            retrieved_at=retrieved_at,
        ),
        "qualification": {
            "officialQualificationCode": args.jmcd,
            "nameKo": args.qualification_name,
        },
        "recordCount": len(schedule_records),
        "records": schedule_records,
        "warnings": schedule_warnings,
        "missingScheduleDoesNotImplyDiscontinued": True,
    }
    fees_payload = {
        "schemaVersion": "1.0.0",
        "status": "retrieved",
        "source": source_metadata(
            operation="getFeeList",
            response=fee_response,
            jmcd=args.jmcd,
            jm_parameter=fee_parameter,
            casing_status=fee_casing,
            retrieved_at=retrieved_at,
        ),
        "qualification": {
            "officialQualificationCode": args.jmcd,
            "nameKo": args.qualification_name,
        },
        "recordCount": len(fee_records),
        "records": fee_records,
    }
    metadata_payload = {
        "schemaVersion": "1.0.0",
        "lastSuccessfulRetrieval": retrieved_at,
        "qualification": {
            "officialQualificationCode": args.jmcd,
            "nameKo": args.qualification_name,
        },
        "sources": [
            schedules_payload["source"],
            fees_payload["source"],
        ],
    }

    outputs = {
        args.output_dir / "exam-schedules.json": json_bytes(
            schedules_payload
        ),
        args.output_dir / "exam-fees.json": json_bytes(fees_payload),
        args.output_dir / "source-metadata.json": json_bytes(
            metadata_payload
        ),
    }
    if args.schedule_sample_xml:
        outputs[args.schedule_sample_xml] = sanitize_xml(
            schedule_response.raw_xml, [api_key]
        )
    if args.fee_sample_xml:
        outputs[args.fee_sample_xml] = sanitize_xml(
            fee_response.raw_xml, [api_key]
        )
    atomic_write_batch(outputs)

    print(
        f"Fetched {len(schedule_records)} schedule and {len(fee_records)} "
        f"fee records over HTTPS for qualification code {args.jmcd}; "
        f"jm parameter={schedule_parameter}/{fee_parameter}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except QNetError as exc:
        print(f"Q-Net examination fetch failed: {exc}")
        raise SystemExit(1)
