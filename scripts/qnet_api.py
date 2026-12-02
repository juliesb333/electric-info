#!/usr/bin/env python3
"""Shared secure client and parsers for the legacy Q-Net public APIs."""

from __future__ import annotations

import json
import os
import re
import socket
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Iterable


QUALIFICATION_LIST_BASE = (
    "https://openapi.q-net.or.kr/api/service/rest/"
    "InquiryListNationalQualifcationSVC"
)
EXAM_INFORMATION_BASE = (
    "https://openapi.q-net.or.kr/api/service/rest/"
    "InquiryTestInformationNTQSVC"
)
SUCCESS_CODES = {"0", "00"}
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504, 522}
SERVICE_KEY_PARAMETERS = ("serviceKey", "ServiceKey")
JM_CODE_PARAMETERS = ("jmCd", "jmcd")
USER_AGENT = "CertPath-QNet-Collector/1.0"


class QNetError(RuntimeError):
    """Base error with messages safe to print in CI logs."""


class TransportSecurityError(QNetError):
    """Raised when HTTPS is unavailable or a downgrade is attempted."""


class APIResponseError(QNetError):
    def __init__(self, result_code: str | None, result_message: str | None):
        self.result_code = result_code
        self.result_message = result_message
        super().__init__(
            f"Q-Net API rejected the response: resultCode={result_code or 'missing'}, "
            f"resultMsg={result_message or 'missing'}"
        )


class ResponseValidationError(QNetError):
    """Raised when an API response cannot be accepted as structured data."""


class HTTPSOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old_scheme = urllib.parse.urlsplit(req.full_url).scheme.lower()
        new_scheme = urllib.parse.urlsplit(newurl).scheme.lower()
        if old_scheme == "https" and new_scheme != "https":
            raise TransportSecurityError(
                "Q-Net attempted to redirect an HTTPS request to non-HTTPS."
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class QNetResponse:
    operation: str
    result_code: str
    result_message: str
    items: list[dict[str, str | None]]
    raw_xml: bytes
    service_key_parameter: str


class RateLimiter:
    def __init__(
        self,
        minimum_interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ):
        self.minimum_interval = max(0.0, minimum_interval)
        self.clock = clock
        self.sleeper = sleeper
        self._last_request: float | None = None

    def wait(self) -> None:
        now = self.clock()
        if self._last_request is not None:
            remaining = self.minimum_interval - (now - self._last_request)
            if remaining > 0:
                self.sleeper(remaining)
        self._last_request = self.clock()


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_api_xml(
    raw_xml: bytes,
) -> tuple[str, str, list[dict[str, str | None]]]:
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError as exc:
        raise ResponseValidationError("Q-Net returned malformed XML.") from exc

    result_code = None
    result_message = None
    for element in root.iter():
        name = _local_name(element.tag)
        if name == "resultCode" and result_code is None:
            result_code = (element.text or "").strip()
        elif name == "resultMsg" and result_message is None:
            result_message = (element.text or "").strip()

    if result_code is None:
        raise ResponseValidationError("Q-Net XML is missing resultCode.")
    if result_code not in SUCCESS_CODES:
        raise APIResponseError(result_code, result_message)

    items: list[dict[str, str | None]] = []
    for item_element in root.iter():
        if _local_name(item_element.tag) != "item":
            continue
        item: dict[str, str | None] = {}
        for child in list(item_element):
            item[_local_name(child.tag)] = (
                child.text.strip() if child.text and child.text.strip() else None
            )
        items.append(item)

    return result_code, result_message or "", items


def sanitize_text(value: str, secrets: Iterable[str]) -> str:
    sanitized = value
    for secret in secrets:
        if not secret:
            continue
        sanitized = sanitized.replace(secret, "[REDACTED]")
        sanitized = sanitized.replace(
            urllib.parse.quote(secret, safe=""), "[REDACTED]"
        )
        sanitized = sanitized.replace(
            urllib.parse.quote_plus(secret), "[REDACTED]"
        )
    sanitized = re.sub(
        r"(?i)(serviceKey|ServiceKey)=([^&\s]+)",
        r"\1=[REDACTED]",
        sanitized,
    )
    return sanitized


def sanitize_xml(raw_xml: bytes, secrets: Iterable[str]) -> bytes:
    text = sanitize_text(raw_xml.decode("utf-8", errors="replace"), secrets)
    text = re.sub(
        r"(?is)<(serviceKey|ServiceKey)>.*?</\1>",
        r"<\1>[REDACTED]</\1>",
        text,
    )
    return text.encode("utf-8")


def safe_endpoint(url: str) -> str:
    """Return a diagnostic URL with userinfo, query, and fragment removed."""
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or "unknown-host"
    if parsed.port:
        host = f"{host}:{parsed.port}"
    path = parsed.path or "/"
    return urllib.parse.urlunsplit((parsed.scheme, host, path, "", ""))


def describe_transport_failure(
    exc: BaseException, operation_url: str, attempts: int
) -> str:
    """Classify a transport failure without exposing request parameters."""
    endpoint = safe_endpoint(operation_url)
    prefix = f"endpoint={endpoint}; attempts={attempts}"

    if isinstance(exc, urllib.error.HTTPError):
        server = (exc.headers.get("Server") or "unspecified").strip()
        retry_after = (exc.headers.get("Retry-After") or "").strip()
        detail = f"HTTP status {exc.code}; server={server}"
        if retry_after:
            detail += f"; retry-after={retry_after}"
        if exc.code == 522:
            detail += (
                "; HTTPS gateway reached, but its upstream origin "
                "connection timed out"
            )
        return f"{prefix}; layer=http; {detail}"

    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, socket.gaierror):
        layer = "dns"
        detail = "DNS resolution failed"
    elif isinstance(reason, ssl.SSLCertVerificationError):
        layer = "tls-certificate"
        detail = "TLS certificate validation failed"
    elif isinstance(reason, ssl.SSLError):
        layer = "tls-handshake"
        detail = "TLS negotiation failed"
    elif isinstance(reason, ConnectionRefusedError):
        layer = "tcp"
        detail = "TCP connection was refused"
    elif isinstance(reason, (TimeoutError, socket.timeout)):
        layer = "connection-or-read-timeout"
        detail = "connection or response timed out"
    elif isinstance(reason, OSError):
        layer = "tcp-or-os"
        detail = f"operating-system transport error ({type(reason).__name__})"
        if reason.errno is not None:
            detail += f"; errno={reason.errno}"
    else:
        layer = "transport"
        detail = f"transport error ({type(reason).__name__})"
    return f"{prefix}; layer={layer}; {detail}"


def normalize_yyyymmdd(value: str | None) -> tuple[str | None, str | None]:
    if value is None or not value.strip():
        return None, None
    raw = value.strip()
    if not re.fullmatch(r"\d{8}", raw):
        return None, f"Invalid YYYYMMDD value: {raw}"
    try:
        parsed = date(int(raw[:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None, f"Invalid calendar date: {raw}"
    return parsed.isoformat(), None


def atomic_write_batch(files: dict[Path, bytes]) -> None:
    temporary_files: list[tuple[Path, Path]] = []
    try:
        for path, content in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary_name = tempfile.mkstemp(
                prefix=f".{path.name}.", dir=path.parent
            )
            temporary_path = Path(temporary_name)
            with os.fdopen(fd, "wb") as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            temporary_files.append((temporary_path, path))
        for temporary_path, destination in temporary_files:
            os.replace(temporary_path, destination)
    finally:
        for temporary_path, _ in temporary_files:
            temporary_path.unlink(missing_ok=True)


def json_bytes(payload: dict) -> bytes:
    return (
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")


def update_json_after_success(
    path: Path, producer: Callable[[], dict]
) -> None:
    payload = producer()
    atomic_write_batch({path: json_bytes(payload)})


class QNetClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 20.0,
        retries: int = 2,
        minimum_interval: float = 0.35,
        opener=None,
        sleeper: Callable[[float], None] = time.sleep,
    ):
        if not api_key:
            raise QNetError("DATA_GO_KR_API_KEY is not configured.")
        self.api_key = api_key
        self.timeout = timeout
        self.retries = max(0, retries)
        self.sleeper = sleeper
        self.opener = opener or urllib.request.build_opener(
            HTTPSOnlyRedirectHandler()
        )
        self.rate_limiter = RateLimiter(
            minimum_interval, sleeper=sleeper
        )
        self._secure_operations: set[str] = set()

    def _open(self, request: urllib.request.Request) -> bytes:
        last_error: Exception | None = None
        operation_url = request.full_url
        for attempt in range(self.retries + 1):
            self.rate_limiter.wait()
            try:
                with self.opener.open(
                    request, timeout=self.timeout
                ) as response:
                    final_scheme = urllib.parse.urlsplit(
                        response.geturl()
                    ).scheme.lower()
                    if final_scheme != "https":
                        raise TransportSecurityError(
                            "Q-Net response did not remain on HTTPS."
                        )
                    return response.read()
            except urllib.error.HTTPError as exc:
                last_error = exc
                if (
                    exc.code in RETRYABLE_HTTP_CODES
                    and attempt < self.retries
                ):
                    self.sleeper(min(2**attempt, 4))
                    continue
                raise QNetError(
                    "Q-Net request failed: "
                    + describe_transport_failure(
                        exc, operation_url, attempt + 1
                    )
                ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt < self.retries:
                    self.sleeper(min(2**attempt, 4))
                    continue
                raise QNetError(
                    "Q-Net request failed: "
                    + describe_transport_failure(
                        exc, operation_url, attempt + 1
                    )
                ) from exc
        raise QNetError(
            "Q-Net request failed: "
            + describe_transport_failure(
                last_error or RuntimeError("unknown failure"),
                operation_url,
                self.retries + 1,
            )
        )

    def verify_https_support(self, operation_url: str) -> None:
        if operation_url in self._secure_operations:
            return
        if urllib.parse.urlsplit(operation_url).scheme.lower() != "https":
            raise TransportSecurityError(
                "Q-Net credentials may only be sent to HTTPS endpoints."
            )

        request = urllib.request.Request(
            operation_url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/xml"},
        )
        try:
            self._open(request)
        except QNetError as exc:
            cause = exc.__cause__
            secure_client_error = (
                isinstance(cause, urllib.error.HTTPError)
                and 400 <= cause.code < 500
                and cause.code != 429
            )
            if not secure_client_error:
                raise TransportSecurityError(
                    "Q-Net HTTPS preflight failed; no credentialed request "
                    f"was sent. {exc}"
                ) from exc
        self._secure_operations.add(operation_url)

    def request(
        self,
        service_base: str,
        operation: str,
        params: dict[str, str] | None = None,
        *,
        service_key_parameters: tuple[str, ...] = SERVICE_KEY_PARAMETERS,
    ) -> QNetResponse:
        operation_url = f"{service_base.rstrip('/')}/{operation}"
        self.verify_https_support(operation_url)
        base_params = dict(params or {})
        last_error: Exception | None = None

        for service_key_parameter in service_key_parameters:
            request_params = {
                **base_params,
                service_key_parameter: self.api_key,
            }
            url = operation_url + "?" + urllib.parse.urlencode(
                request_params
            )
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/xml",
                },
            )
            try:
                raw_xml = self._open(request)
                result_code, result_message, items = parse_api_xml(raw_xml)
                return QNetResponse(
                    operation=operation,
                    result_code=result_code,
                    result_message=result_message,
                    items=items,
                    raw_xml=raw_xml,
                    service_key_parameter=service_key_parameter,
                )
            except APIResponseError as exc:
                last_error = APIResponseError(
                    exc.result_code,
                    sanitize_text(exc.result_message or "", [self.api_key]),
                )
                continue

        if last_error:
            raise last_error
        raise QNetError(f"Q-Net request failed for operation {operation}.")


def api_key_from_environment() -> str:
    value = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not value:
        raise QNetError("DATA_GO_KR_API_KEY is not configured.")
    return value
