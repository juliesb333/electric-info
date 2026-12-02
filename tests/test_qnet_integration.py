from __future__ import annotations

import json
import socket
import ssl
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURES = ROOT / "tests/fixtures/qnet"
sys.path.insert(0, str(SCRIPTS))

from fetch_exam_information import (  # noqa: E402
    extract_unambiguous_amounts,
    normalize_fee_items,
    normalize_schedule_items,
)
from fetch_qualification_list import (  # noqa: E402
    build_payload,
)
from qnet_api import (  # noqa: E402
    APIResponseError,
    QNetClient,
    QNetResponse,
    QNetError,
    ResponseValidationError,
    TransportSecurityError,
    describe_transport_failure,
    normalize_yyyymmdd,
    parse_api_xml,
    sanitize_text,
    sanitize_xml,
    update_json_after_success,
)
from validate_data import (  # noqa: E402
    build_match_report,
    duplicate_values,
    validate_catalog,
)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def response_from_fixture(name: str, operation: str = "mock") -> QNetResponse:
    raw = fixture(name)
    result_code, result_message, items = parse_api_xml(raw)
    return QNetResponse(
        operation=operation,
        result_code=result_code,
        result_message=result_message,
        items=items,
        raw_xml=raw,
        service_key_parameter="serviceKey",
    )


class QNetXMLTests(unittest.TestCase):
    def test_leading_zero_qualification_code_is_preserved(self):
        response = response_from_fixture("qualification_list_success.xml")
        payload = build_payload(response, "2027-01-01T00:00:00+00:00")
        self.assertEqual(
            payload["records"][0]["officialQualificationCode"], "0012"
        )

    def test_invalid_credentials_are_rejected(self):
        with self.assertRaises(APIResponseError) as context:
            parse_api_xml(fixture("invalid_credentials.xml"))
        self.assertEqual(context.exception.result_code, "30")

    def test_empty_success_response_is_valid(self):
        code, _, items = parse_api_xml(fixture("empty_success.xml"))
        self.assertEqual(code, "00")
        self.assertEqual(items, [])

    def test_api_error_is_rejected(self):
        with self.assertRaises(APIResponseError):
            parse_api_xml(fixture("api_error.xml"))

    def test_malformed_xml_is_rejected(self):
        with self.assertRaises(ResponseValidationError):
            parse_api_xml(b"<response>")


class ScheduleAndFeeTests(unittest.TestCase):
    def test_schedule_dates_are_normalized_and_raw_values_preserved(self):
        response = response_from_fixture("schedule_success.xml")
        records, warnings = normalize_schedule_items(response.items)
        self.assertEqual(
            records[0]["dates"]["writtenRegistration"]["start"],
            "2027-01-10",
        )
        self.assertEqual(
            records[0]["raw"]["docregstartdt"], "20270110"
        )
        self.assertEqual(warnings, [])

    def test_invalid_date_is_not_invented(self):
        response = response_from_fixture("schedule_invalid_date.xml")
        records, warnings = normalize_schedule_items(response.items)
        self.assertIsNone(
            records[0]["dates"]["writtenRegistration"]["start"]
        )
        self.assertEqual(
            records[0]["raw"]["docregstartdt"], "20270230"
        )
        self.assertEqual(len(warnings), 1)
        self.assertEqual(normalize_yyyymmdd("20270230")[0], None)

    def test_unambiguous_fee_amounts_are_extracted(self):
        response = response_from_fixture("fee_success.xml")
        records = normalize_fee_items(response.items)
        self.assertEqual(
            [item["amount"] for item in records[0]["extractedAmounts"]],
            [19400, 22600],
        )
        self.assertIn("19,400원", records[0]["originalText"])

    def test_missing_fee_remains_missing(self):
        response = response_from_fixture("fee_missing.xml")
        records = normalize_fee_items(response.items)
        self.assertIsNone(records[0]["originalText"])
        self.assertEqual(records[0]["extractedAmounts"], [])

    def test_ambiguous_unlabeled_amounts_are_not_extracted(self):
        contents = "금액 10,000원 또는 20,000원"
        self.assertEqual(extract_unambiguous_amounts(contents), [])


class MatchingAndPreservationTests(unittest.TestCase):
    def test_duplicate_entries_are_reported(self):
        response = response_from_fixture("duplicate_qualifications.xml")
        payload = build_payload(response, "2027-01-01T00:00:00+00:00")
        self.assertTrue(
            duplicate_values(
                payload["records"], "officialQualificationCode"
            )
        )
        self.assertTrue(validate_catalog(payload) == [])

    def test_ambiguous_names_are_not_automatically_matched(self):
        catalog = {
            "records": [
                {
                    "officialQualificationCode": "0001",
                    "nameKo": "전기기사",
                },
                {
                    "officialQualificationCode": "0002",
                    "nameKo": "전기 기사",
                },
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "legacy.csv"
            source.write_text(
                "slug,종분류,직무번호,종목,인정학점_전문,인정학점_학사\n"
                "jeongi-gisa,전기일반,02,전기기사,20,30\n",
                encoding="utf-8",
            )
            report = build_match_report(catalog, source)
        self.assertEqual(report["summary"]["matchedCount"], 0)
        self.assertEqual(report["summary"]["ambiguousCount"], 1)

    def test_existing_valid_file_is_preserved_when_producer_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.json"
            original = {"status": "retrieved", "records": [{"id": "old"}]}
            path.write_text(json.dumps(original), encoding="utf-8")

            def fail():
                raise RuntimeError("mock request failure")

            with self.assertRaises(RuntimeError):
                update_json_after_success(path, fail)
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")), original
            )


class CredentialSafetyTests(unittest.TestCase):
    def test_credentials_are_removed_from_text_and_xml(self):
        secret = "encoded%2Bmock/key"
        text = (
            "https://example.invalid?serviceKey="
            + secret
            + "&value=1"
        )
        self.assertNotIn(secret, sanitize_text(text, [secret]))
        xml = (
            f"<response><serviceKey>{secret}</serviceKey></response>"
        ).encode()
        sanitized = sanitize_xml(xml, [secret]).decode()
        self.assertNotIn(secret, sanitized)
        self.assertIn("[REDACTED]", sanitized)

    def test_https_downgrade_is_rejected(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def geturl(self):
                return "http://openapi.q-net.or.kr/mock"

            def read(self):
                return fixture("empty_success.xml")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        client = QNetClient(
            "mock-secret",
            retries=0,
            minimum_interval=0,
            opener=FakeOpener(),
        )
        with self.assertRaises(TransportSecurityError):
            client._open(
                type("Request", (), {"full_url": "https://example.invalid"})()
            )

    def test_failed_https_preflight_never_sends_credential(self):
        requested_urls = []

        class FailingOpener:
            def open(self, request, timeout):
                requested_urls.append(request.full_url)
                raise urllib.error.HTTPError(
                    request.full_url,
                    522,
                    "mock unavailable origin",
                    {},
                    None,
                )

        client = QNetClient(
            "never-send-this-secret",
            retries=0,
            minimum_interval=0,
            opener=FailingOpener(),
        )
        with self.assertRaises(TransportSecurityError):
            client.request(
                "https://openapi.q-net.or.kr/mock",
                "getList",
            )
        self.assertEqual(len(requested_urls), 1)
        self.assertNotIn("never-send-this-secret", requested_urls[0])
        self.assertNotIn("serviceKey", requested_urls[0])

    def test_retries_are_bounded(self):
        attempts = []

        class FailingOpener:
            def open(self, request, timeout):
                attempts.append(request.full_url)
                raise urllib.error.URLError("mock timeout")

        client = QNetClient(
            "mock-secret",
            retries=2,
            minimum_interval=0,
            opener=FailingOpener(),
            sleeper=lambda _: None,
        )
        request = type(
            "Request", (), {"full_url": "https://example.invalid"}
        )()
        with self.assertRaises(QNetError):
            client._open(request)
        self.assertEqual(len(attempts), 3)

    def test_http_522_diagnostic_identifies_upstream_timeout(self):
        error = urllib.error.HTTPError(
            "https://example.invalid/getList?serviceKey=do-not-log",
            522,
            "mock origin timeout",
            {"Server": "cloudflare", "Retry-After": "120"},
            None,
        )
        diagnostic = describe_transport_failure(
            error,
            "https://example.invalid/getList?serviceKey=do-not-log",
            3,
        )
        self.assertIn("layer=http", diagnostic)
        self.assertIn("HTTP status 522", diagnostic)
        self.assertIn("upstream origin connection timed out", diagnostic)
        self.assertIn("server=cloudflare", diagnostic)
        self.assertNotIn("do-not-log", diagnostic)
        self.assertNotIn("serviceKey", diagnostic)

    def test_dns_failure_is_identified(self):
        error = urllib.error.URLError(
            socket.gaierror(-2, "mock name lookup failure")
        )
        diagnostic = describe_transport_failure(
            error, "https://example.invalid/getList", 1
        )
        self.assertIn("layer=dns", diagnostic)

    def test_tcp_refusal_is_identified(self):
        error = urllib.error.URLError(
            ConnectionRefusedError("mock refusal")
        )
        diagnostic = describe_transport_failure(
            error, "https://example.invalid/getList", 1
        )
        self.assertIn("layer=tcp", diagnostic)

    def test_tls_certificate_failure_is_identified(self):
        error = urllib.error.URLError(
            ssl.SSLCertVerificationError("mock certificate failure")
        )
        diagnostic = describe_transport_failure(
            error, "https://example.invalid/getList", 1
        )
        self.assertIn("layer=tls-certificate", diagnostic)

    def test_timeout_is_identified(self):
        error = urllib.error.URLError(TimeoutError("mock timeout"))
        diagnostic = describe_transport_failure(
            error, "https://example.invalid/getList", 1
        )
        self.assertIn("layer=connection-or-read-timeout", diagnostic)


if __name__ == "__main__":
    unittest.main()
